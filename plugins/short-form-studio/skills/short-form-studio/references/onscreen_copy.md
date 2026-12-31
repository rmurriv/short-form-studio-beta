# On-screen words: headlines, cards and the call to action

For **text on the video only**: the written headline, card text and the closing call to action. Not for choosing clips,
post captions, scripts or ads. `scripts/onscreen_copy.py` holds the checks; `storyboard.py` and `cards.py` run them.

## Know who it is for (asked once per client, then saved)

| Field | What it is |
| --- | --- |
| `copy.audience` | Who is watching, and what they want or struggle with |
| `copy.offer` | What the client sells or stands for |
| `copy.goal` | `engage` (follows, comments, shares) or `lead` (someone gets in touch). Confirm it for each batch |
| `copy.cta` | The exact call to action. Empty = none on screen |

`profile.py save "<client>" --set copy.audience="…"`. It belongs to one client: never carry an audience, offer or call to
action over to another client, and never save one in the universal default (it is refused).

Then, for each short, write one line for yourself: the motive under the topic (pride, status, comfort, fear, belonging,
relief). The words aim at that motive.

## The headline

- **Only when it helps:** the spoken opening is weak, or a stranger would miss the context. A strong spoken opening
  stands alone. Most shorts need no headline.
- **True to the clip:** the clip backs up every claim and pays off the promise. If a fact isn't in the clip, leave it out.
  Each option names the words in the clip that prove it (`"from"`).
- **Take the angle the clip already carries.** Don't force pain onto a happy story.
- **Write 10, offer the best 3** with the storyboard, each from a different angle, the recommended one first.
- It may show before the words are spoken. Only the headline and the call to action may; captions and cards appear as
  they are said.
- About 3 seconds from the first frame, 8 words at most.

| Angle | What it does |
| --- | --- |
| `pain` | Names one moment the viewer has lived, not a general problem |
| `benefit` | Names the outcome they want, not the activity |
| `curiosity` | Opens a question the clip answers |
| `story` | Drops them into a moment with something at stake |
| `number` | Uses a figure said in the clip, made easy to picture |

## All on-screen text

- Fewest words, simplest words. Cut a third, then look again. Stop when cutting more loses meaning.
- Say the result, not the feature: "Sleep through the storm", not "Impact-rated installation".
- Specific beats general: a moment, an object, a number from the clip.
- Strong verbs, no padding ("really", "just", "actually"). One idea per card. "You" where it fits.
- Read it aloud. If it sounds stiff, rewrite it.
- Write for a stranger deciding in a split second, not for existing fans.

## The closing call to action

- Only when the client has a saved `copy.cta`: one action, worded exactly as saved.
- It shows over the last seconds and never makes the short longer: the short still ends on its last word.

## Before showing the storyboard

1. Would a stranger stop for this?
2. Does the clip prove it and pay it off?
3. Is it a result, not a feature?
4. Can any word go?
