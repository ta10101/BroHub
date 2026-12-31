# BroHub

A small desktop app for Windows, macOS and Linux that runs a **Holo Edge Node**, a **Holochain Wind Tunnel runner**, or both, and can link them to your **Unyt** account.

**[Try the web demo](https://brohub.vercel.app)** · **[Download](https://github.com/ta10101/BroHub/releases)** · [Install guide](#install)

This is a community project. It is not made or endorsed by Holo, Holochain or Unyt.

![BroHub with an edge node running](docs/my-nodes.png)

## Try it in your browser

The [web demo](https://brohub.vercel.app) simulates the app. It runs no nodes, and nothing you do in it is sent or saved. It only accepts an example key, so there is nowhere to paste your own.

<a href="https://brohub.vercel.app"><img src="docs/demo.png" alt="The web demo with a simulated edge node running" width="560"></a> <a href="https://brohub.vercel.app"><img src="docs/demo-phone.png" alt="The web demo on a phone" width="260"></a>

## Install

You need [Docker](https://docs.docker.com/get-started/get-docker/) first: Docker Desktop on Windows and macOS, Docker Desktop or Docker Engine on Linux. BroHub does not need administrator rights.

Download the file for your computer from the [Releases page](https://github.com/ta10101/BroHub/releases):

| System | File | Install |
| --- | --- | --- |
| Windows 10 or 11 | `BroHub-windows-setup.exe` | Run it and follow the steps |
| macOS, Apple silicon | `BroHub-macos-apple-silicon.dmg` | Open it and drag BroHub to Applications |
| macOS, Intel | `BroHub-macos-intel.dmg` | Open it and drag BroHub to Applications |
| Linux, 64-bit Intel/AMD | `BroHub-linux-x64.tar.gz` | See below |

```
tar -xzf BroHub-linux-x64.tar.gz
./BroHub-linux/install.sh
```

**The first time you open it**, Windows or macOS will warn you, because the app is not signed:

- **Windows:** choose **More info**, then **Run anyway**.
- **macOS:** close the warning, then go to **System Settings → Privacy & Security** and choose **Open Anyway**.

To check a download, compare it with `SHA256SUMS.txt` on the same release.

### Uninstall

In BroHub, stop your nodes first. To erase the edge node's data as well, use **Advanced → Delete edge node and data**.

- **Windows:** Settings → Apps → BroHub → Uninstall
- **macOS:** move BroHub from Applications to the Trash
- **Linux:** `./BroHub-linux/install.sh --uninstall`

## Use it

1. Start Docker, then open BroHub.
2. If you have a Unyt account, paste your **public** key (it starts with `uhCAk`) and press **Save key**.
3. Press **Start edge node**, or **Start Wind Tunnel…** on a dedicated computer. The first start downloads the node, which can take several minutes.

The first time you start Wind Tunnel, BroHub shows the programme's terms. Nothing starts until you accept them:

![The Wind Tunnel terms](docs/wind-tunnel-terms.png)

It also warns you every time, before Wind Tunnel starts:

![The warning shown before Wind Tunnel starts](docs/wind-tunnel-warning.png)

The **Advanced** tab has the node name, Unyt log collector address and node versions:

![The Advanced tab](docs/advanced.png)

## How it keeps you safe

- **Only your Unyt public key is used.** The app checks it for typos and refuses anything else, such as a recovery phrase, without saving it. The box is cleared as soon as you press Save.
- **The edge node has no special access.** It runs without extra privileges and opens no ports on your computer.
- **Wind Tunnel is different.** Its runner needs `--privileged` and host networking, which is effectively root access to the system Docker runs on. BroHub never starts it by itself and asks every time. Holochain recommends a dedicated computer with no other containers.
- **It only touches its own containers**, `brohub-edgenode` and `brohub-wind-tunnel`. Edge node data stays in the `brohub-edgenode-data` volume until you choose **Delete edge node and data**.
- **An edge node is only updated when you ask**, because a new Holochain version may not read older data.

## Linking to Unyt

> **Payment is not confirmed for BroHub.** The Holochain Foundation pays HoloFuel to Wind Tunnel hosts under its [participation terms](https://holochain.org/wind-tunnel-terms). Those terms describe nodes that run Holo's own software, and do not mention community apps such as this one. Until the Foundation says otherwise, do not expect to be paid for a node started with BroHub. The route Holo documents is its own [node software](https://github.com/Holo-Host/node-manager).

- **Wind Tunnel:** your public key and the time you accepted the terms are attached to the runner, under the names Holo's own software uses. The key is shown on Holochain's public status page. If you change your key, you are asked to accept the terms again.
- **Edge node:** the key is passed to the node, but usage is only reported once you also set a log collector address (Advanced tab) and install an app that has a Unyt agreement. Both come from Unyt or Holo. If a node has already registered with one key, changing the key does not move it to another; delete the node and its data to start again.

Simply keeping an edge node running is not known to pay anything.

## Good to know

- Wind Tunnel on Windows and macOS runs inside Docker Desktop's virtual machine and has not been confirmed to work there.
- Docker installed through Snap on Linux may not be able to read BroHub's settings folder, which stops Wind Tunnel linking.
- An edge node does not appear on the Wind Tunnel status page. Only Wind Tunnel runners do.

- The edge node runs whichever Holochain version Holo publishes. As of December 2026 that is 0.6.1-rc.3.

## Develop

Python 3.10 or newer with Tk. There are no other requirements to run it.

```
python main.py
python -m pip install -r requirements-build.txt
python -m pytest tests
packaging/build.sh
```

`build.sh` makes the installer for the system you run it on (use Git Bash on Windows, with [Inno Setup 6](https://jrsoftware.org/isinfo.php)). Every push builds all systems, then installs, opens and uninstalls each one. Pushing a tag such as `v0.1.0` also creates a draft release.

The web demo is the `demo` folder, plain HTML, CSS and JavaScript. Vercel publishes it on every push to `main`. It copies the app's wording by hand, so update it when the app's window changes.
