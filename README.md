# BroHub

A small desktop app for Windows, macOS and Linux that runs a **Holo Edge Node**, a **Holochain Wind Tunnel runner**, or both, and can link them to your **Unyt** account.

This is a community project. It is not made or endorsed by Holo, Holochain or Unyt.

## Use it

1. Install [Docker](https://docs.docker.com/get-started/get-docker/) and start it.
2. Open BroHub. If you have a Unyt account, paste your **public** key (it starts with `uhCAk`) and press **Save key**.
3. Press **Start edge node**, or **Start Wind Tunnel…** on a dedicated computer.

The builds are not signed, so Windows and macOS warn you the first time you open the app.

## How it keeps you safe

- **Only your Unyt public key is used.** The app checks it for typos and refuses anything else, such as a recovery phrase, without saving it. The box is cleared as soon as you press Save.
- **The edge node has no special access.** It runs without extra privileges and opens no ports on your computer.
- **Wind Tunnel is different.** Its runner needs `--privileged` and host networking, which is effectively root access to the system Docker runs on. BroHub never starts it by itself and asks every time. Holochain recommends a dedicated computer with no other containers.
- **It only touches its own containers**, `brohub-edgenode` and `brohub-wind-tunnel`. Edge node data stays in the `brohub-edgenode-data` volume until you choose **Delete edge node and data**.
- **An edge node is only updated when you ask**, because a new Holochain version may not read older data.

## Linking to Unyt

- **Wind Tunnel:** your public key is attached to the runner and shown on Holochain's public status page.
- **Edge node:** the key is passed to the node, but usage is only reported once you also set a log collector address (Advanced tab) and install an app that has a Unyt agreement. Both come from Unyt or Holo. If a node has already registered with one key, changing the key does not move it to another; delete the node and its data to start again.

BroHub attaches your key. Whether anything is credited or paid is up to Unyt and Holo.

## Good to know

- Wind Tunnel on Windows and macOS runs inside Docker Desktop's virtual machine and has not been confirmed to work there.
- Docker installed through Snap on Linux may not be able to read BroHub's settings folder, which stops Wind Tunnel linking.
- An edge node does not appear on the Wind Tunnel status page. Only Wind Tunnel runners do.

## Develop

Python 3.10 or newer with Tk. There are no other requirements to run it.

```
python main.py
python -m pip install -r requirements-build.txt
python -m pytest tests
python -m PyInstaller --windowed --onefile --name BroHub main.py
```

Pushing a tag such as `v0.1.0` builds every system and creates a draft release.
