# Installing iris

iris has two parts. The **broker** serves the dashboard and needs no GPU. An **agent** runs on each machine with an
NVIDIA GPU. One machine can run both.

**What has been tested:** the broker and agent on Ubuntu, in Docker and natively. Everything else below follows from
what each part needs and is marked **untested**. If you try one,
[tell us how it went](https://github.com/smk762/argus-iris/issues/new/choose).

| Your machine | Runs | Status |
|---|---|---|
| [Ubuntu, Debian](#ubuntu-and-debian) | broker and agent | Ubuntu tested; Debian untested |
| [Fedora](#fedora) | broker and agent | untested |
| [Arch](#arch) | broker and agent | untested |
| [Windows](#windows) | broker and agent | untested |
| [macOS, Raspberry Pi](#macos-and-raspberry-pi-broker-only) | broker only | untested on the hardware |

## One machine with a GPU

Once your platform's [prerequisites](#prerequisites-by-platform) are in place:

```bash
mkdir iris && cd iris
for f in compose.yaml iris.yaml policy.yaml; do
  curl -fsSLO https://raw.githubusercontent.com/smk762/argus-iris/main/deploy/standalone/$f
done
docker compose up -d
```

Open <http://localhost:8120/ui/>.

### Check it worked

1. `docker compose ps` shows `broker` and `agent` as `Up`.
2. The **GPUs** tab shows `gpu0` with your card's name and its VRAM within a few seconds.
3. **Services** lists ComfyUI and Ollama. They show **down** unless they answer on `localhost:8188` and
   `localhost:11434`. Edit `iris.yaml` to point at yours or remove them, then `docker compose restart broker`.

Nothing is unloaded or stopped until you turn it on: admission only watches, and the policy only reports.

If the card is missing, `docker compose logs agent` says why; see [Troubleshooting](operating.md#troubleshooting).

## Prerequisites by platform

Every GPU machine needs an NVIDIA driver, Docker with the Compose plugin, and the
[NVIDIA Container Toolkit](https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/install-guide.html).
This command shows all three work, and should print your card:

```bash
docker run --rm --gpus all ubuntu nvidia-smi
```

### Ubuntu and Debian

Install the driver from your distribution, Docker Engine from
[Docker's instructions](https://docs.docker.com/engine/install/), and the Container Toolkit from NVIDIA's apt
repository. Then register the runtime and restart Docker:

```bash
sudo nvidia-ctk runtime configure --runtime=docker
sudo systemctl restart docker
```

### Fedora

*Untested.* Install the driver from [RPM Fusion](https://rpmfusion.org/Howto/NVIDIA), then Docker Engine and the
Container Toolkit, and register the runtime as for Ubuntu.

- Fedora ships Podman, which iris has not been tested with: see
  [Docker, Podman and processes outside containers](compatibility.md#docker-podman-and-processes-outside-containers).
- SELinux may block the containers from reading `iris.yaml` and `policy.yaml`, or the agent from reaching the Docker
  socket. `sudo ausearch -m avc -ts recent` shows what was refused.

### Arch

*Untested.* Install `nvidia` (or `nvidia-open`), `docker`, `docker-compose` and `nvidia-container-toolkit` with
pacman, then register the runtime as for Ubuntu.

### Windows

*Untested.* Use Docker Desktop with the WSL 2 backend and a current NVIDIA driver on Windows. Turn on
**Settings → Resources → Network → Enable host networking**. In PowerShell:

```powershell
mkdir iris; cd iris
foreach ($f in "compose.yaml", "iris.yaml", "policy.yaml") {
  Invoke-WebRequest "https://raw.githubusercontent.com/smk762/argus-iris/main/deploy/standalone/$f" -OutFile $f
}
docker compose up -d
```

WSL does not report per-process GPU memory, so expect to see VRAM used by ComfyUI and Ollama models only. Whether the
containers reach an Ollama or ComfyUI installed natively on Windows at `localhost` is also unchecked.

## macOS and Raspberry Pi: broker only

These have no NVIDIA GPU, so they run the broker and dashboard for GPU machines elsewhere on your network. Do not run
a bare `docker compose up -d`: it would also start the agent, which needs a GPU.

1. Download the three files as [above](#one-machine-with-a-gpu). On Docker Desktop, turn on host networking.
2. Replace the contents of `iris.yaml` with an empty setup. GPU machines add themselves later:

   ```yaml
   nodes: {}
   services: []
   admission: observe
   ```

3. Let other machines reach the broker, and start it alone:

   ```bash
   echo "IRIS_BIND=0.0.0.0" >> .env
   docker compose up -d broker
   ```

   Anyone on your network can then read the dashboard. Changing anything still needs a token, sent over plain HTTP:
   do this only on a network you trust, or put a TLS proxy in front.

4. Open the dashboard's **Connect** tab, press **Add a GPU host**, and run the command it gives you on the GPU
   machine. It asks for the operator token: `docker compose exec broker argus-iris token --operator`.
   [Pairing a GPU machine](operating.md#pairing-a-gpu-machine) covers ports and errors.

## Without Docker

See the [README](../README.md#quickstart-one-machine-one-gpu): `uvx` or `pip`, on Python 3.12 or later.
