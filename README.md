# No frills API Wrapper

A Home Assistant integration that sends simple, configured HTTP requests. Paste an example request, pick how each value in it can be changed, and get a **Send** button plus a **Last result** sensor.

Built for things like H.264 encoders (`http://10.0.13.213/setpro.cgi?playindex=1`), but works with any simple endpoint.

## Install

**HACS:** add this repository as a custom repository (category: Integration), install, restart Home Assistant.

**Manual:** copy `custom_components/nofrills_api_wrapper` into your Home Assistant `config/custom_components/` folder and restart.

Then go to **Settings > Devices & services > Add integration > No frills API Wrapper**.

## Setup

1. **Endpoint:** name, host (`http://10.0.13.213`), path (`/setpro.cgi?playindex=1`), authentication (none, basic or digest), username, password, method, timeout.
2. **Variables:** every query value in the path, and every `{placeholder}` (for example `/api/{channel}/set`), becomes a variable. For each one choose:
   - **Number:** default, min, max, step. Shown as a number box.
   - **Dropdown:** allowed values, one per line, optionally `label=value` (`Studio A=1`). Shown as a dropdown.
   - **On/off:** what to send for on and off (`1`/`0`, `true`/`false`). Shown as a switch.
   - **Text:** default, max length, optional pattern. Shown as a text field.

Add the integration again for each extra command or device. To read state (for example the current channel), add another entry for the device's "get" URL and read the **Last result** sensor.

## Editing after setup

Open **Settings > Devices & services > No frills API Wrapper**, then the ⋮ menu on an entry, and choose **Reconfigure**. You get the same screens, filled in with the current settings: name, host, path, login, method, timeout, and each variable's type, default and accepted values. Leave the password empty to keep the current one. Saving reloads the entry. Variables that are no longer in the path have their entities removed, and a variable whose settings changed starts from its new default.

## Entities

| Entity | What it does |
| --- | --- |
| One per variable | Holds the value used on the next send. Restored after restart. Changing it sends nothing. |
| Send (button) | Sends the request with the current values. |
| Last result (sensor) | `ok`, `error` or `never_sent`. Attributes: `url`, `status_code`, `body`, `error`, `elapsed_ms`, `sent_at`. |
| Response (sensor) | What the device returned, kept across restarts (first 255 characters). With a **Response pattern** set in setup or Reconfigure, only the value it picks out, for example `<channel>(\d+)</channel>` shows `2`. `unknown` when the pattern does not match. |

## Automations

Use the `nofrills_api_wrapper.send` action to send in one step, with one-off values that are not saved:

```yaml
action: nofrills_api_wrapper.send
data:
  config_entry_id: <pick the entry in the UI editor>
  variables:
    playindex: 3        # dropdowns accept the label or the value
response_variable: result   # optional: result.body, result.status_code
```

## Development

```bash
python3.13 -m venv .venv && . .venv/bin/activate
pip install -r requirements_test.txt ruff
ruff check . && pytest
```
