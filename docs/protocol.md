# Serial protocol

Newline-delimited JSON over USB serial at 115200 baud, in both directions. The PC opens the port with DTR and RTS low, so connecting doesn't reset the board. Lines longer than 2 KB are dropped.

## PC → device

Every message carries `t` (its type), `now` (epoch seconds), `tz` (local UTC offset in seconds) and `lang` (`en`, `es`). That way the board keeps the clock without NTP and shows its own texts in the bridge's language. The bridge sends a message only when its content changed, and repeats `act` every 30 s as a keepalive. If nothing arrives for 90 s, the board shows itself as disconnected.

| `t` | Example | Meaning |
|---|---|---|
| `usage` | `{"t":"usage","h5":23.2,"h5r":1796412600,"wk":27.0,"wkr":1796641200,"sc":0,"scn":"Fable","scr":1796641200,"x":false}` | % **used** of the 5-hour and weekly limits, and their reset times. `sc*` is the model-scoped weekly limit, if any. `x` says whether extra usage is enabled. |
| `act` | `{"t":"act","mood":"working","txt":"Editing pet.cpp","proj":"ClaudeGotchi","n":1}` | Mood: `sleep`, `idle`, `thinking`, `working`, `waiting` or `done`. Also an ASCII status line, the project, and the number of busy sessions. |
| `today` | `{"t":"today","in":1932,"out":818759,"cr":205442260,"cw":2491547,"cost":72.38,"msgs":60,"model":"Opus 5.5","ctx":12,"ctxt":120000,"days":[…7],"lbl":[…7]}` | Today's tokens: `in` input, `out` output, `cr` cache read, `cw` cache write. Then API-equivalent `cost` in $, prompts, model, current context (`ctx` %, `ctxt` tokens), and 7-day totals with their labels. |
| `codes` | `{"t":"codes","new":true,"list":[{"id":3,"svc":"GitHub","code":"48213977","ts":1796410000}]}` | Up to 4 recent codes, newest first. With `new` set, the board jumps to the codes tab. |
| `game` | `{"t":"game","hu":70,"ha":80,"co":55,"po":1,"ate":13,"act":0,"own":[0,11],"cost":50,"n":51}` | Needs: `hu` hunger and `ha` happiness (0–100). Then `co` coins, `po` poops, `ate` total bites, `act` active pet index, `own` owned pet indices, `cost` roll cost, `n` catalogue size. When `ate` grows, the pet plays the eating animation. |
| `roll` | `{"t":"roll","i":11,"dup":false,"seq":1}` | Result of a roll. `dup` means it was already owned, which refunds 10 coins. |
| `toast` | `{"t":"toast","txt":"Copied!","ms":1500}` | Short message over the top bar. |
| `show` | `{"t":"show","s":4}` | Switch to a tab: 0 pet, 1 usage, 2 today, 3 codes, 4 gacha. Used for screenshots. |
| `shot` | `{"t":"shot","f":4000000}` | Read the screen back from the panel and send it (see below). `f` is the SPI read clock; above ~8 MHz the CYD returns wrong colours. |

Pet indices refer to the order in `bridge/claudegotchi/pets.json`, which is the same as in `firmware/src/pets_data.h`.

## Device → PC

| Message | Sent when |
|---|---|
| `{"t":"hello"}` | Every 3 s until the board hears from the bridge. The bridge then resends its full state. |
| `{"t":"screen","s":1}` | The tab changed. |
| `{"t":"pet"}` | The pet was tapped. |
| `{"t":"clean"}` | A poop was tapped. |
| `{"t":"roll"}` | The Roll button was pressed. |
| `{"t":"use","i":11}` | An owned pet was made the active one. |
| `{"t":"refresh"}` | The usage tab was tapped. The bridge ignores it if it fetched less than 60 s ago. |
| `{"t":"copy","id":3}` | A code was tapped. The bridge copies a code to the clipboard, or opens a sign-in link in the default browser, and answers with a toast. |

### Screenshots

In reply to `shot`, the board sends one line per screen row and then `#end`:

```
#<row>:<base64>
```

The payload of each row is a list of `(run length, colour high byte, colour low byte)` triplets in RGB565. Flat UI rows shrink to a few bytes, so a whole screen takes about 3 s at 115200 baud. `bridge/claudegotchi/screenshot.py` turns the rows into a PNG.
