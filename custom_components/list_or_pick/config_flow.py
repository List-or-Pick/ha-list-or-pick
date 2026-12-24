"""Connect an account, and set up who votes at home."""

import asyncio
from collections.abc import Mapping
import html
from typing import Any, override

import probatio as vol

from homeassistant.components.person.const import DOMAIN as PERSON_DOMAIN
from homeassistant.config_entries import (
    SOURCE_REAUTH,
    SOURCE_RECONFIGURE,
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    ConfigSubentryData,
    ConfigSubentryFlow,
    OptionsFlowWithReload,
    SubentryFlowResult,
)
from homeassistant.const import CONF_TOKEN
from homeassistant.core import HomeAssistant, callback
from homeassistant.data_entry_flow import section
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    BooleanSelector,
    EntitySelector,
    EntitySelectorConfig,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
)

from .const import (
    CONF_CLOSE_WHEN_VOTED,
    CONF_CLOSING_SOON_MINUTES,
    CONF_DISPLAY_NAME,
    CONF_IS_ACCOUNT_HOLDER,
    CONF_KEEP_HOURS,
    CONF_MIN_POLL_SECONDS,
    CONF_NOTIFY_ACTION,
    CONF_PERSON,
    CONF_SERVER,
    CONF_SHOW,
    CONF_TABLET_VOTING,
    CONF_VOTER_KEY,
    CONF_VOTER_NAMES,
    DEFAULT_CLOSE_WHEN_VOTED,
    DEFAULT_CLOSING_SOON_MINUTES,
    DEFAULT_KEEP_HOURS,
    DOMAIN,
    LOGGER,
    MAX_POLL,
    MAX_VOTER_NAME,
    NAMES_FULL,
    NAMES_HIDDEN,
    NAMES_INITIAL,
    SERVERS,
    SHOW_BOTH,
    SHOW_CREATED,
    SHOW_SHARED,
    SUBENTRY_VOTER,
)
from .pylistorpick import (
    DeviceLink,
    LinkedAccount,
    ListOrPickClient,
    ListOrPickError,
    ListOrPickLinkDeniedError,
    ListOrPickLinkExpiredError,
    poll_for_token,
    start_device_link,
)
from .util import async_user_agent, async_version, async_voter_key

SECTION_ADVANCED = "advanced"
CONF_PEOPLE = "people"
CONF_ME = "me"


def _person_name(hass: HomeAssistant, person: str) -> str:
    """Return the name to suggest for a person."""
    state = hass.states.get(person)
    return (state.name if state else person)[:MAX_VOTER_NAME]


class ListOrPickConfigFlow(ConfigFlow, domain=DOMAIN):
    """Connect an account by approving a code on another screen."""

    _server = "production"
    _link: DeviceLink | None = None
    _link_task: asyncio.Task[LinkedAccount] | None = None
    _account: LinkedAccount
    # Revoked when the dialog closes, unless an entry took it over
    _unused_token: str | None = None

    @classmethod
    @callback
    @override
    def async_get_supported_subentry_types(
        cls, config_entry: ConfigEntry
    ) -> dict[str, type[ConfigSubentryFlow]]:
        return {SUBENTRY_VOTER: VoterSubentryFlow}

    @staticmethod
    @callback
    @override
    def async_get_options_flow(config_entry: ConfigEntry) -> ListOrPickOptionsFlow:
        return ListOrPickOptionsFlow()

    @override
    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Explain what connecting means."""
        errors: dict[str, str] = {}
        if user_input is not None:
            self._server = user_input[SECTION_ADVANCED][CONF_SERVER]
            if await self._async_start_link():
                return await self.async_step_link()
            errors["base"] = "cannot_connect"
        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {
                    vol.Required(SECTION_ADVANCED): section(
                        vol.Schema(
                            {
                                vol.Required(
                                    CONF_SERVER, default=self._server
                                ): SelectSelector(
                                    SelectSelectorConfig(
                                        options=list(SERVERS),
                                        translation_key=CONF_SERVER,
                                        mode=SelectSelectorMode.DROPDOWN,
                                    )
                                )
                            }
                        ),
                        {"collapsed": True},
                    )
                }
            ),
            errors=errors,
        )

    async def async_step_reauth(
        self, entry_data: Mapping[str, Any]
    ) -> ConfigFlowResult:
        """Connect again after the account was disconnected."""
        self._server = entry_data[CONF_SERVER]
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask before showing a code that expires."""
        return await self._async_step_confirm("reauth_confirm", user_input)

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Replace the connection of an account that still works."""
        self._server = self._get_reconfigure_entry().data[CONF_SERVER]
        return await self._async_step_confirm("reconfigure", user_input)

    async def _async_step_confirm(
        self, step_id: str, user_input: dict[str, Any] | None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            if await self._async_start_link():
                return await self.async_step_link()
            errors["base"] = "cannot_connect"
        return self.async_show_form(step_id=step_id, errors=errors)

    async def _async_start_link(self) -> bool:
        """Get a code. Returns whether that worked."""
        try:
            self._link = await start_device_link(
                async_get_clientsession(self.hass),
                SERVERS[self._server],
                user_agent=await async_user_agent(self.hass),
                client_version=await async_version(self.hass),
                instance_name=self.hass.config.location_name,
            )
        except ListOrPickError as err:
            LOGGER.debug("Could not start linking: %s", err)
            return False
        return True

    async def async_step_link(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Show the code until it is approved, refused or expired."""
        assert self._link
        if self._link_task is None:
            self._link_task = self.hass.async_create_task(
                poll_for_token(
                    async_get_clientsession(self.hass),
                    SERVERS[self._server],
                    self._link,
                    user_agent=await async_user_agent(self.hass),
                )
            )
        if not self._link_task.done():
            url = html.escape(self._link.verification_uri_complete)
            return self.async_show_progress(
                step_id="link",
                progress_action="approve",
                description_placeholders={
                    "code": self._link.user_code,
                    "url": self._link.verification_uri,
                    "url_complete": self._link.verification_uri_complete,
                    "qr": f'<ha-qr-code data="{url}" scale="5"></ha-qr-code>',
                    "minutes": str(self._link.expires_in // 60),
                },
                progress_task=self._link_task,
            )
        task, self._link_task = self._link_task, None
        try:
            self._account = task.result()
            self._unused_token = self._account.access_token
        except ListOrPickLinkDeniedError:
            return self.async_show_progress_done(next_step_id="access_denied")
        except ListOrPickLinkExpiredError:
            return self.async_show_progress_done(next_step_id="link_expired")
        except ListOrPickError as err:
            LOGGER.debug("Linking failed: %s", err)
            return self.async_show_progress_done(next_step_id="link_failed")
        return self.async_show_progress_done(next_step_id="linked")

    async def async_step_access_denied(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Stop, because the person refused."""
        return self.async_abort(reason="access_denied")

    async def async_step_link_failed(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Stop, because the server gave an answer we don't know."""
        return self.async_abort(reason="cannot_connect")

    async def async_step_link_expired(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Offer a new code."""
        return await self._async_step_confirm("link_expired", user_input)

    async def _async_disconnect(self, token: str) -> None:
        """Revoke a token that is no longer used."""
        client = ListOrPickClient(
            async_get_clientsession(self.hass),
            SERVERS[self._server],
            token,
            user_agent=await async_user_agent(self.hass),
        )
        try:
            await client.disconnect()
        except ListOrPickError as err:
            LOGGER.debug("Could not revoke a token: %s", err)

    async def async_step_linked(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Use the approved connection."""
        existing = await self.async_set_unique_id(self._account.user_id)
        data = {CONF_TOKEN: self._account.access_token, CONF_SERVER: self._server}
        if self.source in (SOURCE_REAUTH, SOURCE_RECONFIGURE):
            entry = (
                self._get_reauth_entry()
                if self.source == SOURCE_REAUTH
                else self._get_reconfigure_entry()
            )
            if entry.unique_id != self._account.user_id:
                return self.async_abort(reason="wrong_account")
            await self._async_disconnect(entry.data[CONF_TOKEN])
            self._unused_token = None
            return self.async_update_reload_and_abort(entry, data=data)
        if existing:
            return self.async_abort(reason="already_configured")
        if self.hass.states.async_entity_ids(PERSON_DOMAIN):
            return await self.async_step_household()
        return self._async_create([])

    async def async_step_household(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Choose who votes at home."""
        if user_input is not None:
            people: list[str] = user_input.get(CONF_PEOPLE, [])
            me: str | None = user_input.get(CONF_ME)
            if me and me not in people:
                people = [me, *people]
            voters: list[ConfigSubentryData] = []
            for person in people:
                key = await async_voter_key(self.hass, person)
                name = _person_name(self.hass, person)
                voters.append(
                    ConfigSubentryData(
                        data={
                            CONF_PERSON: person,
                            CONF_DISPLAY_NAME: name,
                            CONF_IS_ACCOUNT_HOLDER: person == me,
                            CONF_VOTER_KEY: key,
                        },
                        subentry_type=SUBENTRY_VOTER,
                        title=name,
                        unique_id=key,
                    )
                )
            return self._async_create(voters)
        people = self.hass.states.async_entity_ids(PERSON_DOMAIN)
        # Suggest the person who shares a first name with the account
        first_name = (self._account.display_name or "").partition(" ")[0].casefold()
        matches = [
            person
            for person in people
            if _person_name(self.hass, person).partition(" ")[0].casefold()
            == first_name
        ]
        return self.async_show_form(
            step_id="household",
            data_schema=self.add_suggested_values_to_schema(
                vol.Schema(
                    {
                        vol.Optional(CONF_PEOPLE): EntitySelector(
                            EntitySelectorConfig(domain=PERSON_DOMAIN, multiple=True)
                        ),
                        vol.Optional(CONF_ME): EntitySelector(
                            EntitySelectorConfig(domain=PERSON_DOMAIN)
                        ),
                    }
                ),
                {
                    CONF_PEOPLE: people,
                    CONF_ME: matches[0] if len(matches) == 1 else None,
                },
            ),
            description_placeholders={"account": self._account.display_name or "-"},
        )

    @callback
    def _async_create(self, voters: list[ConfigSubentryData]) -> ConfigFlowResult:
        self._unused_token = None
        name = self._account.display_name
        return self.async_create_entry(
            title=f"List or Pick ({name})" if name else "List or Pick",
            data={
                CONF_TOKEN: self._account.access_token,
                CONF_SERVER: self._server,
            },
            subentries=voters,
        )

    @callback
    @override
    def async_remove(self) -> None:
        """Stop waiting when the dialog is closed."""
        if self._link_task:
            self._link_task.cancel()
        if self._unused_token:
            self.hass.async_create_task(self._async_disconnect(self._unused_token))


class ListOrPickOptionsFlow(OptionsFlowWithReload):
    """Change what is shown and how often it updates."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Show the options."""
        if user_input is not None:
            return self.async_create_entry(
                data={
                    **user_input,
                    CONF_KEEP_HOURS: int(user_input[CONF_KEEP_HOURS]),
                    CONF_CLOSING_SOON_MINUTES: int(
                        user_input[CONF_CLOSING_SOON_MINUTES]
                    ),
                    CONF_MIN_POLL_SECONDS: int(user_input[CONF_MIN_POLL_SECONDS]),
                }
            )
        options = self.config_entry.options

        def choice(key: str, default: str, choices: list[str]) -> dict[Any, Any]:
            return {
                vol.Required(
                    key, default=str(options.get(key, default))
                ): SelectSelector(
                    SelectSelectorConfig(options=choices, translation_key=key)
                )
            }

        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    **choice(
                        CONF_SHOW, SHOW_BOTH, [SHOW_BOTH, SHOW_CREATED, SHOW_SHARED]
                    ),
                    **choice(
                        CONF_KEEP_HOURS, str(DEFAULT_KEEP_HOURS), ["12", "24", "48"]
                    ),
                    **choice(
                        CONF_VOTER_NAMES,
                        NAMES_INITIAL,
                        [NAMES_INITIAL, NAMES_FULL, NAMES_HIDDEN],
                    ),
                    vol.Required(
                        CONF_CLOSE_WHEN_VOTED,
                        default=options.get(
                            CONF_CLOSE_WHEN_VOTED, DEFAULT_CLOSE_WHEN_VOTED
                        ),
                    ): BooleanSelector(),
                    **choice(
                        CONF_CLOSING_SOON_MINUTES,
                        str(DEFAULT_CLOSING_SOON_MINUTES),
                        ["15", "30", "60"],
                    ),
                    vol.Required(
                        CONF_MIN_POLL_SECONDS,
                        default=options.get(CONF_MIN_POLL_SECONDS, 0),
                    ): NumberSelector(
                        NumberSelectorConfig(
                            min=0,
                            max=MAX_POLL.total_seconds(),
                            step=15,
                            mode=NumberSelectorMode.BOX,
                            unit_of_measurement="s",
                        )
                    ),
                }
            ),
        )


class VoterSubentryFlow(ConfigSubentryFlow):
    """Add or change someone who votes at home."""

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        """Add someone."""
        return await self._async_step_voter("user", user_input)

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        """Change someone."""
        return await self._async_step_voter("reconfigure", user_input)

    async def _async_step_voter(
        self, step_id: str, user_input: dict[str, Any] | None
    ) -> SubentryFlowResult:
        entry = self._get_entry()
        current = self._get_reconfigure_subentry() if step_id == "reconfigure" else None
        others = [
            subentry
            for subentry in entry.subentries.values()
            if subentry.subentry_type == SUBENTRY_VOTER and subentry is not current
        ]
        errors: dict[str, str] = {}
        if user_input is not None:
            person = current.data[CONF_PERSON] if current else user_input[CONF_PERSON]
            key = (
                current.data[CONF_VOTER_KEY]
                if current
                else await async_voter_key(self.hass, person)
            )
            name = user_input.get(CONF_DISPLAY_NAME, "").strip() or _person_name(
                self.hass, person
            )
            if any(other.unique_id == key for other in others):
                errors[CONF_PERSON] = "already_added"
            if len(name) > MAX_VOTER_NAME:
                errors[CONF_DISPLAY_NAME] = "name_too_long"
            if user_input[CONF_IS_ACCOUNT_HOLDER] and any(
                other.data[CONF_IS_ACCOUNT_HOLDER] for other in others
            ):
                errors[CONF_IS_ACCOUNT_HOLDER] = "account_holder_exists"
            if not errors:
                data = {
                    CONF_PERSON: person,
                    CONF_DISPLAY_NAME: name,
                    CONF_IS_ACCOUNT_HOLDER: user_input[CONF_IS_ACCOUNT_HOLDER],
                    CONF_TABLET_VOTING: user_input[CONF_TABLET_VOTING],
                    CONF_VOTER_KEY: key,
                }
                if notify := user_input.get(CONF_NOTIFY_ACTION):
                    data[CONF_NOTIFY_ACTION] = notify
                self._async_update_entities(entry)
                if current:
                    return self.async_update_and_abort(
                        entry, current, data=data, title=name
                    )
                return self.async_create_entry(title=name, data=data, unique_id=key)

        fields: dict[Any, Any] = {}
        if current is None:
            fields[vol.Required(CONF_PERSON)] = EntitySelector(
                EntitySelectorConfig(domain=PERSON_DOMAIN)
            )
        fields |= {
            vol.Optional(CONF_DISPLAY_NAME): TextSelector(),
            vol.Required(CONF_IS_ACCOUNT_HOLDER, default=False): BooleanSelector(),
            vol.Required(CONF_TABLET_VOTING, default=True): BooleanSelector(),
            vol.Optional(CONF_NOTIFY_ACTION): SelectSelector(
                SelectSelectorConfig(
                    options=[
                        f"notify.{service}"
                        for service in sorted(
                            self.hass.services.async_services_for_domain("notify")
                        )
                        if service.startswith("mobile_app_")
                    ],
                    custom_value=True,
                    mode=SelectSelectorMode.DROPDOWN,
                )
            ),
        }
        return self.async_show_form(
            step_id=step_id,
            data_schema=self.add_suggested_values_to_schema(
                vol.Schema(fields), user_input or (current.data if current else {})
            ),
            errors=errors,
        )

    @callback
    def _async_update_entities(self, entry: ConfigEntry) -> None:
        """Show who is still waiting to vote, once the change is saved."""
        if coordinator := getattr(entry, "runtime_data", None):
            self.hass.loop.call_soon(coordinator.async_update_listeners)
