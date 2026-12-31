// A simulation of the BroHub window. It makes no network requests and stores nothing.
"use strict";
const $ = (id) => document.getElementById(id);
const EXAMPLE = "uhCAkDM-p0oBsRJn5Ebpk8c_TNkrp2NEwF9C5ppJq8cE77I-n3qfO";
const shorten = (key) => `${key.slice(0, 10)}…${key.slice(-6)}`;
const TABS = ["nodes", "advanced", "activity"];
const WARNING = `Wind Tunnel lets the Holochain team run performance tests on this computer.

To do that it needs what is effectively full (root) access to the system Docker runs on. Holochain recommends a dedicated computer with nothing else in Docker, not one holding personal or work files.

Your node name, and your Unyt public key if you added one, will be visible on a public status page.`;

let state, timer;

function say(text, colour = "") {
  $("message").textContent = text;
  $("message").className = colour;
}

function log(text) {
  $("log").textContent += text + "\n";
  $("log").scrollTop = $("log").scrollHeight;
}

function status(id, text, colour) {
  $(id).textContent = text;
  $(id).className = `status ${colour}`;
}

function draw() {
  const { key, edge, tunnel, busy } = state;
  status("key-status", key ? `Saved: ${shorten(key)}` : "No key saved. Nodes work without one.", key ? "green" : "grey");
  status("edge-status", edge ? "Running Holochain 0.6.1-rc.3. Ready." : "Not running", edge ? "green" : "grey");
  status("tunnel-status", tunnel ? "Running as brohub-example. Holochain reports: Ready." + (key && key === state.tunnelKey ? " Linked to your Unyt key." : "") : "Not running", tunnel ? "green" : "grey");
  const allowed = {
    example: !busy, save: !busy && $("key").value !== "", remove: !busy && key !== "",
    "edge-start": !busy && !edge, "edge-stop": !busy && edge, "edge-log": !busy && edge,
    "tunnel-start": !busy && !tunnel, "tunnel-stop": !busy && tunnel, "tunnel-log": !busy && tunnel,
    "edge-update": !busy, "edge-delete": !busy,
  };
  for (const [id, on] of Object.entries(allowed)) $(id).disabled = !on;
  $("progress").hidden = !busy;
}

function show(name, focus = false) {
  for (const tab of TABS) {
    const on = tab === name;
    $(tab).hidden = !on;
    $(`tab-${tab}`).setAttribute("aria-selected", on);
    $(`tab-${tab}`).tabIndex = on ? 0 : -1;
    if (on && focus) $(`tab-${tab}`).focus();
  }
}

function action(title, ms, done) {
  state.busy = true;
  say(`${title}…`);
  draw();
  timer = setTimeout(() => {
    state.busy = false;
    done();
    say(`${title}: done`, "green");
    draw();
  }, ms);
}

function confirmThen(text, yes) {
  $("confirm-text").textContent = text;
  $("confirm-yes").onclick = () => { $("confirm").close(); yes(); };
  $("confirm").showModal();
  $("confirm-no").focus();
}

function startEdge(title = "Starting edge node") {
  log("Downloading ghcr.io/holo-host/edgenode:latest. The first time can take several minutes.");
  action(title, 2200, () => { state.edge = true; log("Edge node started."); });
}

function startTunnel() {
  const others = state.edge ? "\n\nYour edge node is running here too, and the tests may affect it." : "";
  confirmThen(`${WARNING}${others}\n\nStart Wind Tunnel on this computer? (In this demo, nothing is started.)`, () => {
    log("Downloading ghcr.io/holochain/wind-tunnel-runner:latest. The first time can take several minutes.");
    action("Starting Wind Tunnel", 2200, () => { state.tunnel = true; state.tunnelKey = state.key; log("Wind Tunnel runner started."); });
  });
}

function reset() {
  clearTimeout(timer);
  state = { key: "", edge: false, tunnel: false, tunnelKey: "", busy: false, acceptedFor: null };
  $("key").value = "";
  $("log").textContent = "";
  say("Ready");
  show("nodes");
  draw();
}

$("reset").onclick = reset;
$("example").onclick = () => { $("key").value = EXAMPLE; draw(); $("save").focus(); };
const hint = () => (state.edge || state.tunnel ? " Stop and start your running node to use it." : "");
$("save").onclick = () => { state.key = $("key").value; $("key").value = ""; say("Unyt key saved." + hint(), "green"); draw(); };
$("remove").onclick = () => { state.key = ""; say("Unyt key removed." + hint()); draw(); };

$("edge-start").onclick = () => startEdge();
$("edge-stop").onclick = () => action("Stopping edge node", 900, () => { state.edge = false; });
$("edge-log").onclick = () => { log("--- brohub-edgenode ---\n(In the app, the node's own log appears here.)"); show("activity", true); };
$("edge-update").onclick = () => confirmThen("Download the newest version of the edge node image and restart the node?\n\nA new Holochain version may not be able to read data from an older one.", () => startEdge("Updating edge node"));
$("edge-delete").onclick = () => confirmThen("Permanently delete the edge node, its installed apps and all its data?\n\nThis cannot be undone.", () => action("Deleting edge node", 1200, () => { state.edge = false; }));

$("tunnel-start").onclick = () => {
  if (state.acceptedFor === state.key) return startTunnel();
  $("terms-key").textContent = state.key
    ? `Your payment address:\n${state.key}\nIt must be your HoloFuel address from Unyt. Payments to a wrong address cannot be reversed.`
    : "You have not saved a Unyt key, so nothing can be paid to you.";
  $("accept").checked = false;
  $("terms-go").disabled = true;
  $("terms").showModal();
  $("terms-cancel").focus();
};
$("accept").onchange = () => { $("terms-go").disabled = !$("accept").checked; };
$("terms-go").onclick = () => { state.acceptedFor = state.key; $("terms").close(); startTunnel(); };
$("terms-cancel").onclick = () => $("terms").close();
$("confirm-no").onclick = () => $("confirm").close();
$("tunnel-stop").onclick = () => action("Stopping Wind Tunnel", 900, () => { state.tunnel = false; });
$("tunnel-log").onclick = () => { log("--- brohub-wind-tunnel ---\n(In the app, the runner's own log appears here.)"); show("activity", true); };

TABS.forEach((tab, i) => {
  $(`tab-${tab}`).onclick = () => show(tab);
  $(`tab-${tab}`).onkeydown = (event) => {
    const step = { ArrowRight: 1, ArrowLeft: -1 }[event.key];
    if (step) show(TABS[(i + step + TABS.length) % TABS.length], true);
  };
});
reset();
