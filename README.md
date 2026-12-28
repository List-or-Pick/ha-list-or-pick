<!-- ha-marketplace:exclude-start -->
<img src="custom_components/list_or_pick/brand/icon@2x.png" alt="" width="96">
<!-- ha-marketplace:exclude-end -->

# List or Pick for Home Assistant

My wife and I are indecisive, especially when it comes to where to eat or what show to watch. So we came up with a simple fix: "Do you want to list, or pick?" One of us would list a few options, and the other had to pick one. We were playing List or Pick long before it was an app. It works because "Where should we eat?" has endless answers, but "Which of these three?" is easy, and we both get a say. The app works the same way: make a short list, send it to someone, and let them pick. Use it for restaurants, shows, movies, games, or anything else you can't settle on. I built it with my co-founder, Dave, and it's available on iOS, Android, and the web.

This integration brings your [List or Pick](https://listorpick.com) lists into Home Assistant. The whole house can vote from a dashboard, a phone notification or a QR code, and your automations can react to the winner.

List or Pick is a cloud service. Free accounts can create 5 lists a month while Home
Assistant is connected, and 3 otherwise. Lists from the app and the website count too. Premium
removes that limit. Voting is always free. Premium helps
cover what it costs to run List or Pick, such as hosting and the place, movie and TV information
in the apps.

![The Tonight card while people vote, and after a winner is picked](docs/images/tonight-card.png)

## Requirements

- Home Assistant 2026.11 or newer
- A List or Pick account. You can create one while you connect.

## Install

<!-- ha-marketplace:exclude-start -->
Open List or Pick in the Marketplace of your Home Assistant and install it:

[![Open List or Pick in the Marketplace of your Home Assistant.](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=List-or-Pick&repository=ha-list-or-pick&category=integration)

If the button doesn't work, go to **Settings > Marketplace**, choose **Add from link** and enter
`https://github.com/List-or-Pick/ha-list-or-pick`. Adding a repository this way needs a GitHub
account.
<!-- ha-marketplace:exclude-end -->

Then connect your account:

[![Set up List or Pick in your Home Assistant.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=list_or_pick)

1. Use the button, or go to **Settings > Devices & services > Add integration** and choose
   **List or Pick**.
2. Home Assistant shows a code and a QR code. Scan it with your phone and approve the connection.
   Home Assistant never sees your password.
3. Choose who votes at home, and which of them owns the connected account.

People at home don't need a List or Pick account to vote. Their names are shown to the pick's
creator and other voters. You can add or change voters later on the integration's page.

### Options

| Option | What it does |
|---|---|
| Picks to show | Picks you created, picks shared with you, or both |
| Keep finished picks | 12, 24 or 48 hours after a pick is decided |
| Names of voters | How names appear in the votes sensor: first letter, full name or hidden |
| Close when everyone at home has voted | On by default. Closes a group pick you created once everyone set up as a voter has voted, if there are at least two of them. Turn it off if people outside your home vote too |
| Closing soon | How long before the deadline the `closing_soon` event fires |
| Shortest time between updates | Slows updates down. With 0, List or Pick decides |

## What you get

The account has these entities:

| Entity | What it shows |
|---|---|
| Tonight | The open pick that closes soonest, otherwise the one that was decided last |
| Lists left | How many lists you can still create this month. Unknown when there is no limit |
| Open picks | How many picks are still open |
| Activity | An event for `pick_started`, `vote_cast`, `everyone_voted`, `closing_soon`, `tie`, `winner` and `closed_no_winner` |
| Unread notifications | Disabled by default |

Every pick gets its own device, which disappears some time after the pick is decided:

| Entity | What it shows |
|---|---|
| Status | Voting, tie or decided |
| Winner | The winning option, and how it was picked |
| Votes | The number of votes, and who at home still has to vote |
| Closes | When voting closes, while the pick is open |
| Tie | On while someone has to break a tie |
| My vote | Votes with the connected account. Votes are final, so it becomes unavailable afterwards |
| Send reminder | Reminds the person who was asked to pick |
| Voting QR code | Opens the pick on a phone |

## Actions

| Action | What it does |
|---|---|
| `list_or_pick.create_pick` | Starts a pick with two or three options |
| `list_or_pick.vote` | Votes for the connected account or for someone at home |
| `list_or_pick.get_picks` | Returns all picks with their options and votes |
| `list_or_pick.get_vote_requests` | Returns a notification with voting buttons for everyone who still has to vote |
| `list_or_pick.close` | Decides a pick now, or breaks its tie (administrators and automations) |
| `list_or_pick.extend` | Changes when voting closes |
| `list_or_pick.remind` | Sends a reminder |
| `list_or_pick.delete_pick` | Deletes a pick (administrators and automations) |
| `list_or_pick.track_shared_pick` | Adds a pick that someone shared with you |

`pick` accepts the pick's device, its list ID, its link, or `tonight` for the pick that the Tonight
sensor shows. `option` accepts the option's name or number.

```yaml
action: list_or_pick.create_pick
data:
  title: Dinner tonight?
  options: [Tacos, Ramen, Pizza]
  closes_in: "02:00:00"
```

## The Tonight card

At our house, the Tonight card gets the most use on family movie night. We put up two or three movies and everyone votes. Our kids don't have their own devices, so they make their picks on the dashboard in the kitchen. We usually have a meal plan, but on some nights we use the card to choose which of those meals to make.

The card comes with the integration, so there is nothing else to install. Edit a dashboard, add a
card and search for **List or Pick: Tonight**. If it isn't there right after installing, refresh the
browser.

It shows the open pick that closes soonest. Tap who you are, tap your choice, and confirm. With
several open picks you can switch between them. Once everyone at home has voted, the pick closes and
the winner appears a few seconds later. You can [turn that off](#options). A pick that
someone else made shows whose list it is, and can close before everyone at home has voted. When a pick is decided, the winner takes over the
card. Administrators can start a new pick and break ties on the card.

```yaml
type: custom:list-or-pick-tonight
entity: sensor.list_or_pick_alex_tonight
theme: brand # or ha, to use the colors of your Home Assistant theme
```

The QR code on the card belongs to whoever is selected. Scanning it votes as that person, so nobody
gets a second vote on their phone. Notifications work the same way. To let visitors vote, show the
**Voting QR code** entity of the pick or send them its share link: they vote under their own name.
Someone at home could use that too, so keep it for visitors.

To keep someone off a shared dashboard, turn off **Can vote on a shared dashboard** for that voter.

## Ready-made automations

Blueprints are not installed with the integration. Import the ones you want, then create an
automation from them under **Settings > Automations & scenes > Blueprints**.

| Blueprint | What it does | |
|---|---|---|
| Vote by phone | Sends everyone a notification with a button for each option, and asks again before the pick closes | [Import](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2FList-or-Pick%2Fha-list-or-pick%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Flist_or_pick%2Fhousehold_vote_by_phone.yaml) |
| Winner moment | Pulses the lights gold and announces the winner on a speaker | [Import](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2FList-or-Pick%2Fha-list-or-pick%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Flist_or_pick%2Fwinner_moment.yaml) |
| Weekly pick night | Starts a pick every week, with ideas from a to-do list, when enough people are home | [Import](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2FList-or-Pick%2Fha-list-or-pick%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Flist_or_pick%2Fweekly_pick_night.yaml) |

**Vote by phone** is the one I use at home. When a new pick starts, my iPhone gets a notification with a button for each option, so I can vote without opening the app or walking over to the dashboard. The List or Pick app sends notifications too, but the ones from Home Assistant stand out more to us. If you only set up one of these, I'd start there.

For **Vote by phone**, set a notification action for each voter on the integration's page first.

To build your own, use the **Activity** entity. This one shows a notification in Home Assistant when
a pick is decided:

```yaml
alias: Announce the winner
triggers:
  - trigger: state
    entity_id: event.list_or_pick_alex_activity
    not_from: [unavailable, unknown]
    not_to: [unavailable, unknown]
conditions:
  - condition: state
    entity_id: event.list_or_pick_alex_activity
    attribute: event_type
    state: winner
actions:
  - action: notify.persistent_notification
    data:
      title: "{{ trigger.to_state.attributes.title }}"
      message: "The winner is {{ trigger.to_state.attributes.winner }}."
```

## Updates

The integration asks List or Pick for changes, usually:

- every 30 seconds while there is a tie, or a group vote closes within an hour
- every minute while any other pick is open
- every 5 minutes when nothing is open

After you vote or use an action in Home Assistant, it updates right away.

## Limitations

- Lists created from Home Assistant have text options only. Places and movies need the app or the
  website.
- People at home without an account can vote on open group picks only.
- Someone can vote at home and vote again with the pick's share link or its **Voting QR code** entity,
  because List or Pick can't tell that it is the same person. The QR code on the card doesn't have
  this problem.

## Troubleshooting

- **Entities are unavailable.** List or Pick can't be reached. They come back by themselves.
- **A new list or vote doesn't show up right away.** Changes made in the app or on the website
  usually appear within a minute while a list is open. When nothing is open, a new list can take
  about 5 minutes. Home Assistant checks List or Pick for changes on a schedule, and checks less
  often when there is nothing to vote on. To check now, open the integration's page and choose
  **Reload** in its menu. Votes made in Home Assistant show up right away.
- **Home Assistant asks you to connect again.** The connection was removed under
  **Settings > Connected apps** in List or Pick. Approve a new code with the same account.
- **Something else.** Download the diagnostics from the integration's page and
  [open an issue](https://github.com/List-or-Pick/ha-list-or-pick/issues). Diagnostics don't contain
  names, links or your connection.

## Remove

Open the integration's page, choose **Delete** in its menu, and then remove it from the
Marketplace. This also disconnects Home Assistant from your account.

## Privacy

List or Pick receives the name of your Home Assistant, the versions of Home Assistant and the
integration, the picks you start or change, and the names and votes of the people who vote. It
also receives a random ID for each voter and the IP address your Home Assistant connects from. It
doesn't receive information about your devices, sensors, automations or who is at home.

You can see and disconnect your Home Assistant on the List or Pick website, under
**Settings > Connected apps**. The [privacy policy](https://listorpick.com/privacy) applies.

## How it was made

List or Pick started in late 2025. I built the first version of the website and the service
behind it, and Dave built the iOS and Android apps. We both use Claude, an AI assistant, to help
write the code.

For this integration, Claude did most of the hands-on work. I decided what it should do, and
Claude wrote the code, the tests and much of this page. I run it on the Home Assistant in my own
home, which is where I try out changes.

Every change also goes through automated checks: the integration's own tests, and the validation
that Home Assistant and its Marketplace provide for custom integrations. If something doesn't
work in your home, please
[open an issue](https://github.com/List-or-Pick/ha-list-or-pick/issues).

## License

[Apache 2.0](LICENSE). This integration is made by List or Pick. It is not made or supported by the
Home Assistant project.
