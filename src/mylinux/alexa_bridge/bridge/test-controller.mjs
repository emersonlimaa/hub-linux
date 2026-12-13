import { format, parseArgs } from "node:util";

for (const name of ["log", "info", "debug", "warn", "error", "trace"]) {
    console[name] = (...args) => process.stderr.write(format(...args) + "\n");
}

const { values: options } = parseArgs({
    options: {
        data: { type: "string" },
        code: { type: "string" },
        port: { type: "string", default: "5560" },
        interface: { type: "string" },
        steps: {
            type: "string",
            default: JSON.stringify([
                { name: "Som do PC", action: "off" },
                { name: "Som do PC", action: "on" },
                { action: "signal", id: "mute-on-pc" },
                { name: "Som do PC", action: "wait", onOff: false },
            ]),
        },
    },
});

const report = (data) => process.stdout.write(JSON.stringify(data) + "\n");
const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
const SETTLE_MS = 300;
const POLL_MS = 150;
const WAIT_S = 15;

const { Environment, Logger, ServerNode } = await import("@matter/main");
Logger.level = "warn";
Environment.default.vars.set("storage.path", options.data);
if (options.interface) Environment.default.vars.set("mdns.networkInterface", options.interface);

const controller = await ServerNode.create({
    id: "test-controller",
    network: { port: Number(options.port) },
    controller: { adminFabricLabel: "Teste do MyLinux" },
    commissioning: { enabled: false },
});
await controller.start();
report({ step: "controller", ok: true });

const peer = await controller.peers.commission({ pairingCode: options.code, timeout: 30_000 });
report({ step: "paired", ok: true, id: peer.id });

const byName = new Map();
for (const endpoint of peer.endpoints) {
    const name = endpoint.maybeStateOf?.("bridgedDeviceBasicInformation")?.nodeLabel;
    if (name && endpoint.maybeStateOf("onOff") !== undefined) byName.set(name, endpoint);
}
report({
    step: "devices",
    ok: byName.size > 0,
    devices: [...byName].map(([name, endpoint]) => ({
        name,
        onOff: endpoint.stateOf("onOff").onOff,
        level: endpoint.maybeStateOf("levelControl")?.currentLevel ?? null,
    })),
});

const levelOf = (endpoint) => endpoint.maybeStateOf("levelControl")?.currentLevel ?? null;

async function switchOnOff(endpoint, step) {
    await endpoint.commandsOf("onOff")[step.action]();
    await sleep(SETTLE_MS);
    report({ step: step.action, ok: true, name: step.name, onOff: endpoint.stateOf("onOff").onOff });
}

async function setLevel(endpoint, step) {
    await endpoint.commandsOf("levelControl").moveToLevel({
        level: step.value, transitionTime: 0, optionsMask: {}, optionsOverride: {},
    });
    await sleep(SETTLE_MS);
    report({ step: "level", ok: true, name: step.name, level: endpoint.stateOf("levelControl").currentLevel });
}

async function waitFor(endpoint, step) {
    const deadline = Date.now() + (step.seconds ?? WAIT_S) * 1000;
    const arrived = () =>
        step.level !== undefined
            ? endpoint.stateOf("levelControl").currentLevel === step.level
            : endpoint.stateOf("onOff").onOff === step.onOff;
    while (Date.now() < deadline && !arrived()) await sleep(POLL_MS);
    report({ step: "wait", ok: arrived(), name: step.name, onOff: endpoint.stateOf("onOff").onOff, level: levelOf(endpoint) });
}

const ACTIONS = { on: switchOnOff, off: switchOnOff, level: setLevel, wait: waitFor };

for (const step of JSON.parse(options.steps)) {
    if (step.action === "signal") {
        report({ step: "signal", ok: true, id: step.id });
        continue;
    }
    const endpoint = byName.get(step.name);
    if (!endpoint) {
        report({ step: step.action, ok: false, name: step.name, error: "aparelho não encontrado" });
        continue;
    }
    await ACTIONS[step.action]?.(endpoint, step);
}

await controller.close();
process.exit(0);
