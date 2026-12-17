# Branching conversations

Most chats with a colleague are one question and one answer. A branching conversation is longer: two or three exchanges at a moment that matters, where what you choose and how you say it changes the quarter. There is one for each of the twelve colleagues, written in `org_chart/content/conversations_a.yaml` and `conversations_b.yaml`, run by `org_chart/conversations.py` and offered on the map by `web/convos.py` and `web/convo.js`.

## An example

Kasper has misfired in a fight, lost one, or is simply stressed. When the player walks up to him, the first option is a Curious "You look stressed, Kasper. What's going on?". He says the forecast model is "a bit... jumpy". Asking "Jumpy how?" gets the admission: it is brilliant on last year's data, guesses on this year's, and he has not checked the drift because he wanted it shipped before the fair. Now the player chooses how to lead.

| Choice | Tone | What happens |
| --- | --- | --- |
| "Let's bring Mette in and check it properly before it goes anywhere." | Direct | Kasper grumbles that Mette will find something useful. Readiness +2, the governance lesson, and Mette trusts you more for asking for her sign-off. |
| "I trust you. Take the time you need and check it yourself." | Warm | He checks the drift that night. Kasper trusts you more and his personal story moves on. |
| "Ship it. We'll fix it live." | Joking | He is delighted, then unsure you were joking. The unofficial chatbot comes to a head at half strength, and the governance lesson is recorded. |

Every choice also moves trust by Kasper's personality: he is bold and impatient, so the direct choice earns +5 on top of whatever the choice itself does, and a curious question costs him a point of patience.

## Who and when

| Colleague | Conversation | Offered when |
| --- | --- | --- |
| Kasper | The forecast model is jumpy | misfired, a lost fight, stressed |
| Mette | Eleven former staff can still open the customer table | a data leak, busy, stressed |
| Freja | Four meetings about a one-line fix | stressed, busy, on the bench |
| Søren | The honest forecast | a budget review, the last weeks, stressed, focused |
| Lin | The model was right, the inputs were wrong | a lost fight, misfired, stressed |
| Amira | Samples promised for Thursday | a cancelled customer, busy, chatty |
| Rasmus | Press four's flaky guard | a machine breaks, busy, stressed |
| Nadia | Who has gone quiet (and how you are sleeping) | tired, exhausted, someone off sick, focused |
| Priya | Four thousand nulls labelled as zero | misfired, stressed, her story moving, busy |
| Jonas | A connector small hands cannot press | chatty, focused, a won fight |
| Mikkel | A live AI demo designed on a napkin | chatty, the last weeks, a won fight |
| Birgitte | Clause 9.4 lets the vendor train on customer data | a data leak, busy, focused |

Each happens at most once a quarter. Walking away in the middle ("Let's pick this up later.") counts as having had it.

## The format

```yaml
kasper_shaky_model:
  who: kasper
  when: [misfired, fight_lost, mood_stressed]     # any one is enough
  open: {tone: curious, text: "You look stressed, Kasper. What's going on?"}
  start: open
  nodes:
    open:
      say: ["Stressed? Me? No. Well. The forecast model is a bit... jumpy."]
      choices:
        - {tone: curious, text: "Jumpy how?", to: admit}
        - {tone: direct, text: "Is it ready for the fair or not?", reply: ["..."], effects: [...]}
    admit: {say: [...], choices: [...]}
```

`when` takes any condition from `dialogue_memory.py` (`misfired`, `benched`, `fight_lost`, `tired`, `story_progress`, `shock_data_leak` and the rest), `mood_<mood>` and `trust_<band>`. A choice either goes `to` another node or ends the conversation with `reply` and `effects`, which use the outcomes contract from docs/training.md, so a conversation can change trust (anyone's, not only the speaker's), morale, tiredness, readiness, a story, the notebook, record a lesson, or let a problem come to a head. The loader checks that every node is reached, every choice has a tone and either a next node or a reply, and every condition is known; the tests play every path to its end and check every ending against `outcomes.check`.

## In the browser

`web/talk.py` puts the opener first among a team member's options, with its tone tag, when their state calls for one. Picking it opens the conversation in the dialogue panel through `play.do`: `{action: "convo", id}` gives the colleague's lines and choices, `{action: "convo_pick", choice}` the next node or the end with the events of its effects, and `{action: "convo_leave"}` walks away. The state is kept in `camp.training["convos"]`, so a reload in the middle carries on where it was. The portrait shows how each tone landed and the trust meter moves as you go; if an ending lets a problem come to a head, the panel offers only to face it.
