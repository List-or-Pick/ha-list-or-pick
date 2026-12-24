# List or Pick for Home Assistant

Decide on dinner, a movie or anything else, together. [List or Pick](https://listorpick.com) lets
someone make a list of two or three options and everyone else vote. This integration brings your
picks into Home Assistant, so the whole house can vote from a dashboard, a phone notification or a
QR code, and automations can react to the winner.

List or Pick is a cloud service. Free accounts can create 3 lists a month, including the
ones from Home Assistant, and Premium removes that limit. Voting is always free.

> This integration is still being built and is not released yet.

## Requirements

- Home Assistant 2026.11 or newer
- [HACS](https://hacs.xyz)
- A List or Pick account. You can create one while you connect.

## Install

1. In HACS, add `https://github.com/List-or-Pick/ha-list-or-pick` as a custom repository of type
   **Integration**.
2. Install **List or Pick** and restart Home Assistant.
3. Go to **Settings > Devices & services > Add integration** and choose **List or Pick**.
4. Home Assistant shows a code and a QR code. Scan it with your phone and approve the connection.
   Home Assistant never sees your password.
5. Choose who votes at home, and which of them owns the connected account.

People at home don't need a List or Pick account to vote. Their names are shown to the pick's
creator and other voters. You can add or change voters later on the integration's page.

### Options

| Option | What it does |
|---|---|
| Picks to show | Picks you created, picks shared with you, or both |
| Keep finished picks | 12, 24 or 48 hours after a pick is decided |
| Names of voters | How names appear in the votes sensor: first letter, full name or hidden |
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

The card comes with the integration, so there is nothing else to install. Edit a dashboard, add a
card and search for **List or Pick: Tonight**. If it isn't there right after installing, refresh the
browser.

It shows the open pick that closes soonest. Tap who you are, tap your choice, and confirm. With
several open picks you can switch between them. When a pick is decided, the winner takes over the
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

The [`blueprints`](blueprints/automation/list_or_pick) folder has three automations. Copy them to
`config/blueprints/automation/list_or_pick`, then go to **Settings > Automations & scenes >
Blueprints**.

| Blueprint | What it does |
|---|---|
| Vote by phone | Sends everyone a notification with a button for each option, and asks again before the pick closes |
| Winner moment | Pulses the lights gold and announces the winner on a speaker |
| Weekly pick night | Starts a pick every week, with ideas from a to-do list, when enough people are home |

For **Vote by phone**, set a notification action for each voter on the integration's page first.

## Updates

The integration asks List or Pick for changes. It asks more often while a vote is running and less
often at other times. After you vote or use an action, it updates right away.

## Limitations

- Lists created from Home Assistant have text options only. Places and movies need the app or the
  website.
- People at home without an account can vote on open group picks only.
- Someone can vote at home and vote again by scanning the QR code, because List or Pick can't tell
  that it is the same person.

## Troubleshooting

- **Entities are unavailable.** List or Pick can't be reached. They come back by themselves.
- **Home Assistant asks you to connect again.** The connection was removed under
  **Settings > Connected apps** in List or Pick. Approve a new code with the same account.
- **Something else.** Download the diagnostics from the integration's page and
  [open an issue](https://github.com/List-or-Pick/ha-list-or-pick/issues). Diagnostics don't contain
  names, links or your connection.

## Remove

Open the integration's page, choose **Delete** in its menu, and then remove it from HACS. This also
disconnects Home Assistant from your account.
