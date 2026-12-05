# No frills API Wrapper: review of plan.md and planning ideas

## Decisions from Andrew (Dec 5)
- **Name:** "No frills API Wrapper". Suggested domain (folder and code id): `nofrills_api_wrapper`.
- **Generic, not encoder-specific.** On the second setup screen, every variable detected in the path gets a type, a default and, where it applies, its accepted values. For example, `playindex` could be set to Dropdown with allowed values 1 to 8.
- **Repo:** https://github.com/dotelpenguin/ha-integration-apiwrapper (created Dec 5, nothing pushed yet).
- **Auth is required.** The encoders need a username and password, so basic/digest auth moves into the MVP (M1).
- **One integration entry = one command.** Several encoders and several commands are handled by adding the integration again as many times as needed. No multi-command devices or subentries.
- **Reading state is just another entry.** "Get current channel" is its own entry whose Send button calls the get endpoint and whose result sensor holds the answer. The integration stays simple and reusable, so there's no built-in polling of a separate getter.
- **Personal use first, HACS later.** Build for your own install now, and keep the repo HACS-ready (hacs.json, versioned releases) so publishing is easy later.

## What plan.md gets right
- A clear, concrete use case (switch an H.264 encoder channel via `setpro.cgi?playindex=N`).
- The core loop is small and testable: host + path template, editable variables, a Send button, a result sensor.
- Auto-detecting variables from an example URL is a nice UX touch that native HA doesn't have.

## Worth knowing first: what HA already does
HA's built-in `rest_command` + an `input_number` + a script can already do this in YAML:
```yaml
rest_command:
  encoder_set_channel:
    url: "http://10.0.13.213/setpro.cgi?playindex={{ index }}"
```
So the value of this integration is: UI-only setup (config flow), auto-detected variables, per-device entities, and a response sensor. That's a good reason to build it, but the plan should say so, so scope stays focused on those things.

## Gaps in the current plan
1. **Variable syntax.** Detection only covers query params. Decide whether path segments can be variables too (e.g. `/api/{channel}/set`). Suggest: auto-detect query params, and also support explicit `{name}` placeholders anywhere in the path.
2. **Types (decided: user picks per variable on the second setup screen).** Detection only guesses; the user can change the type and set a default and accepted values for each one:
   - Number -> `number` entity; accepted values = min, max, step
   - Dropdown -> `select` entity; accepted values = a list of allowed values (optionally `label=value`, e.g. `Studio A=1`)
   - Boolean -> `switch` entity; accepted values = the on/off strings sent (e.g. `1`/`0`, `true`/`false`)
   - Text -> `text` entity; accepted values = optional max length or regex pattern
   The default must be checked against the accepted values when saved.
3. **HTTP details.** Username and password (**required for your encoders**; support basic and digest), method (GET/POST), timeout, verify SSL, optional headers/body. Store credentials in the config entry and never log them.
4. **URL encoding** of substituted values (spaces, `&`, etc.).
5. **Result sensor limits.** HA states are capped at 255 chars. Suggest: state = HTTP status or "ok/error", with the body, latency and timestamp as attributes. Optional extraction (JSON path or regex) to turn the response into a meaningful state.
6. **Automations.** Setting a number then pressing the button is two steps and awkward in scripts. Add an action (service), e.g. `nofrills_api_wrapper.send` with optional variable overrides: `{playindex: 5}`.
7. **Editing after setup.** An options flow to change host, path, types, defaults without deleting the integration.
8. **Many entries.** Decided: each command is its own config entry. To make that pleasant: let the entry title be user-named ("Encoder 3 - Set channel"), allow duplicate hosts (don't use the host as the unique ID), and consider a "duplicate this entry" shortcut or remembering the last host/credentials as defaults, since you'll enter the same encoder login many times.
9. **State persistence.** Variable entities should restore their last value after a restart (`RestoreEntity`), falling back to the default.
10. **Reading current state.** Decided: a "get" is just another entry. That makes the result sensor important: response extraction (regex or JSON path) turns a raw reply into a usable value like `5`. An optional "send every N seconds" setting on any entry would give live state without adding a separate polling concept; it's optional and can wait.
11. **Errors and availability.** Timeouts, non-2xx, connection refused: log, mark the result sensor, and maybe raise a repair issue after repeated failures. Never log credentials.

## Architecture sketch
```
custom_components/nofrills_api_wrapper/
  manifest.json      # domain, version, iot_class: local_push/local_polling, config_flow: true
  __init__.py        # setup entry, shared aiohttp session, register action
  config_flow.py     # step user (name, host, path, username/password) -> step variables (type, default, min/max) ; options flow
  const.py
  client.py          # build URL from template + values, send, return status/body (pure, unit-testable)
  parser.py          # detect variables + guess types from an example URL (pure, unit-testable)
  entity.py          # base entity, one HA device per config entry
  number.py / select.py / switch.py / text.py   # variable entities
  button.py          # Send
  sensor.py          # Last result
  services.yaml, strings.json, translations/en.json
tests/               # pytest-homeassistant-custom-component
hacs.json
```
Keeping `parser.py` and `client.py` free of HA imports makes the risky logic easy to test without HA.

## Suggested milestones
- **M0 Scaffold:** repo layout, manifest, HACS metadata, lint (ruff), test harness, a dev HA (devcontainer or docker).
- **M1 MVP (your encoder working):** config flow with name, host, path and username/password (basic + digest), detect query params as integers, number entity + Send button + result sensor (status + body attribute).
- **M2 Types and editing:** per-variable type, default and accepted values on the second screen (Number, Dropdown, Boolean, Text), select/switch/text entities, options flow, restore state.
- **M3 Real-world HTTP:** method, timeout, SSL, URL encoding, the `send` action with overrides.
- **M4 Get commands:** response extraction (regex/JSON path) so a "get channel" entry shows a clean value; optional send-every-N-seconds; quicker setup for repeat entries (duplicate entry or remembered host/login).
- **M5 Polish:** diagnostics download, repairs, translations, CI, HACS release.

## Still open
- Nothing blocking. Next step is M0 (project scaffold) when you're ready.
