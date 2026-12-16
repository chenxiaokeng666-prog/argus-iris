# iris in Home Assistant

This page shows how to see your GPUs in Home Assistant, warm or unload a service from an automation, and open the
iris dashboard from the sidebar, using only what Home Assistant ships with. It needs a few lines of YAML and no
add-on or custom integration. A custom integration that sets this up without YAML is planned
([#153](https://github.com/smk762/argus-iris/issues/153)).

## Where each piece runs

| Piece | Runs on | Notes |
|---|---|---|
| **Home Assistant** | Wherever it runs now | It only makes HTTP requests to the broker. |
| **The broker** (`argus-iris serve`) | Any always-on machine | It needs no GPU. It can be the GPU machine itself, or a Raspberry Pi. |
| **The agent** (`argus-iris agent`) | Each machine with an NVIDIA GPU | It reads the GPU through the NVIDIA driver. |

**The agent does not run on Home Assistant OS.** Home Assistant OS ships no NVIDIA driver, so a GPU in that machine
cannot be read. Put the agent on the machine that has the GPU, as the [README quickstart](../README.md) shows.

A broker started with `IRIS_ZEROCONF=1` on a LAN address advertises itself, and the Home Assistant integration then
offers it without a typed URL ([operating.md](operating.md)).

Home Assistant must be able to reach the broker's port (8120). The standalone install listens on `127.0.0.1` only,
so nothing off that machine reaches it: when Home Assistant is on another machine, set `IRIS_BIND=0.0.0.0`
in an `.env` file beside `compose.yaml` and run `docker compose up -d` again. Anyone who can
reach that port can read your GPU state. Changing anything needs the caller token, and that token must travel only
over TLS or a link you trust (loopback, or a private network you control). Plain HTTP to a LAN bind lets anyone who
can observe the network capture the token and then warm or evict. Terminate TLS in front of the broker before using
a non-loopback bind. The dashboard has the same exposure, because the browser sends the token to that URL. Below,
replace `BROKER` with the broker's host name or IP, and `gpu0` with your node's name
(it is `gpu0` in the standalone install, and shown on the dashboard's GPUs tab).

To add a GPU machine to the broker, open its dashboard's **Connect** tab and copy the one command under **Add a GPU
host** ([operating.md](operating.md#pairing-a-gpu-machine)).

## Sensors

Add this to `configuration.yaml`, then restart Home Assistant:

```yaml
rest:
  - resource: http://BROKER:8120/nodes
    scan_interval: 30
    sensor:
      - name: "GPU gpu0 VRAM used"
        unique_id: iris_gpu0_vram_used
        value_template: "{{ (value_json | selectattr('name', 'eq', 'gpu0') | first).gpu.used_mb }}"
        availability: "{{ (value_json | selectattr('name', 'eq', 'gpu0') | first).gpu is not none }}"
        unit_of_measurement: MiB
        device_class: data_size
        state_class: measurement
      - name: "GPU gpu0 VRAM free"
        unique_id: iris_gpu0_vram_free
        value_template: "{{ (value_json | selectattr('name', 'eq', 'gpu0') | first).gpu.free_mb }}"
        availability: "{{ (value_json | selectattr('name', 'eq', 'gpu0') | first).gpu is not none }}"
        unit_of_measurement: MiB
        device_class: data_size
        state_class: measurement
      - name: "GPU gpu0 loaded"
        unique_id: iris_gpu0_loaded
        value_template: >-
          {{ (value_json | selectattr('name', 'eq', 'gpu0') | first).residents
             | map(attribute='id') | join(', ') or 'nothing' }}
    binary_sensor:
      - name: "GPU gpu0 agent"
        unique_id: iris_gpu0_agent
        value_template: "{{ (value_json | selectattr('name', 'eq', 'gpu0') | first).reachable }}"
        device_class: connectivity
  - resource: http://BROKER:8120/queue
    scan_interval: 30
    sensor:
      - name: "iris queued leases"
        unique_id: iris_queued_leases
        value_template: "{{ value_json | length }}"
        state_class: measurement
  - resource: http://BROKER:8120/health
    scan_interval: 60
    sensor:
      - name: "iris active leases"
        unique_id: iris_active_leases
        value_template: "{{ value_json.leases.active }}"
        state_class: measurement
      - name: "iris version"
        unique_id: iris_version
        value_template: "{{ value_json.version }}"
```

What you get:

| Entity | Shows |
|---|---|
| `sensor.gpu_gpu0_vram_used`, `sensor.gpu_gpu0_vram_free` | The card's memory in MiB. Unavailable until the agent has answered once. |
| `sensor.gpu_gpu0_loaded` | What holds VRAM now, as resident ids (`gpu0/ollama/qwen3:8b`), or `nothing`. These ids are what the unload command below takes. |
| `binary_sensor.gpu_gpu0_agent` | Connected while the broker reaches the GPU machine's agent. |
| `sensor.iris_queued_leases` | Jobs waiting for VRAM. |
| `sensor.iris_active_leases` | Jobs waiting or running. |

For a second GPU, repeat the three `gpu0` sensors and the binary sensor under the same `resource` with the other
node's name. Reading needs no token.

These sensors poll. A change shows up within `scan_interval` seconds.

## Warm and unload from an automation

Warming and unloading change what is on the GPU, so they need the broker's caller token. `argus-iris token` prints
it ([operating.md "Tokens"](operating.md#tokens)). Put it in `secrets.yaml`, with the word `Bearer` in front:

```yaml
iris_bearer: "Bearer PASTE-THE-CALLER-TOKEN-HERE"
```

Then in `configuration.yaml`:

```yaml
rest_command:
  iris_warm:
    url: "http://BROKER:8120/services/{{ service }}/warm"
    method: post
    timeout: 120
    headers:
      authorization: !secret iris_bearer
  iris_evict:
    url: "http://BROKER:8120/residents/{{ resident }}/evict"
    method: post
    timeout: 120
    headers:
      authorization: !secret iris_bearer
```

`service` is a service id from the dashboard's Services tab (`ollama`, `comfyui`). `resident` is a resident id from
`http://BROKER:8120/residents` or the `loaded` sensor (`gpu0/comfyui`, `gpu0/ollama/qwen3:8b`). The timeout is long because the
broker answers an unload only once it has seen the memory come back.

Unload ComfyUI when the gaming PC wakes, and get told if the broker refused:

```yaml
automation:
  - alias: "Free the GPU for gaming"
    triggers:
      - trigger: state
        entity_id: binary_sensor.gaming_pc
        to: "on"
    actions:
      - action: rest_command.iris_evict
        data:
          resident: gpu0/comfyui
        response_variable: iris
      - if: "{{ iris.status != 200 }}"
        then:
          - action: persistent_notification.create
            data:
              title: "iris did not unload ComfyUI"
              message: "{{ iris.status }}: {{ iris.content.detail }}"
```

The broker's answers:

| Status | Meaning |
|---|---|
| 200 | Done. For an unload, `content.confirmed` says whether the GPU's free memory came back. |
| 401 | The token is wrong. Check `secrets.yaml` has `Bearer ` before it. |
| 403 | The broker has no caller token set, or it is report-only and never acts. `detail` says which. |
| 404 | No service or resident with that id. A resident that is not loaded now is a 404. |
| 409 | Refused: the resident is busy or pinned, or the GPU has no room to warm the service. `detail` says why. |

## The dashboard in the sidebar

In Home Assistant: **Settings → Dashboards → Add dashboard → Webpage**, and give it the URL
`http://BROKER:8120/ui/`. To put it on an existing dashboard instead, add a **Webpage** card with the same URL.

Two things to know:

- The page is loaded by your browser, not by Home Assistant, so the browser must reach `BROKER:8120` itself. It will
  not work through Home Assistant's remote access unless the broker is reachable from there too.
- A browser refuses to show an `http://` page inside an `https://` one. If you open Home Assistant over HTTPS, the
  broker must be served over HTTPS as well (behind the same reverse proxy, say).

The dashboard's own warm and unload buttons ask for the caller token once per browser tab.

## How this was checked

The `rest` and `rest_command` blocks were loaded into Home Assistant (the `stable` container image, 2026-12-14)
against a running broker: the sensors returned the card's memory, residents, agent state and lease counts, and both
commands reached the broker with the token and returned its status and `detail`. The example automation was not
run.
