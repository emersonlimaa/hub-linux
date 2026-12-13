import { createInterface } from "node:readline";
import { format, parseArgs } from "node:util";

for (const name of ["log", "info", "debug", "warn", "error", "trace"]) {
    console[name] = (...args) => process.stderr.write(format(...args) + "\n");
}

const { values: options } = parseArgs({
    options: {
        data: { type: "string" },
        port: { type: "string", default: "5540" },
        interface: { type: "string" },
        passcode: { type: "string" },
        discriminator: { type: "string" },
        serial: { type: "string", default: "mylinux-pc" },
        devices: { type: "string", default: '[{"id":"sound","name":"Som do PC","type":"plug"}]' },
        "log-level": { type: "string", default: "warn" },
        version: { type: "string", default: "0" },
    },
});

function emit(event) {
    process.stdout.write(JSON.stringify(event) + "\n");
}

if (!options.data || !options.passcode || !options.discriminator) {
    emit({ event: "error", message: "faltam --data, --passcode e --discriminator" });
    process.exit(2);
}

const { Environment, Logger, ServerNode, Endpoint, VendorId } = await import("@matter/main");
const { QrCode } = await import("@matter/main/types");
const { AggregatorEndpoint } = await import("@matter/main/endpoints/aggregator");
const { BridgedDeviceBasicInformationServer } = await import("@matter/main/behaviors/bridged-device-basic-information");
const { OnOffPlugInUnitDevice } = await import("@matter/main/devices/on-off-plug-in-unit");
const { DimmableLightDevice } = await import("@matter/main/devices/dimmable-light");

const MOMENTARY_MS = 1500;
const NAME_MAX = 32;
const QR_SIZE = 21;
const TEST_VENDOR = 0xfff1;
const PRODUCT_ID = 0x8000;
const DIMMER = "dimmer";

Logger.level = options["log-level"];
const environment = Environment.default;
environment.vars.set("storage.path", options.data);
if (options.interface) environment.vars.set("mdns.networkInterface", options.interface);
environment.vars.set("runtime.signals", true);

const devices = JSON.parse(options.devices);

function versionNumber(text) {
    const [major = 0, minor = 0, patch = 0] = String(text).split(".").map((n) => Number.parseInt(n, 10) || 0);
    return major * 10000 + minor * 100 + patch;
}

function qrMatrix(code) {
    const lines = QrCode.encode(code).split("\n").slice(1, 12);
    const light = { "█": [1, 1], "▀": [1, 0], "▄": [0, 1], "⠀": [0, 0] };
    const matrix = [];
    for (const line of lines) {
        const middle = [...line].slice(1, -1);
        const top = middle.map((c) => (light[c]?.[0] ? "0" : "1")).join("");
        const bottom = middle.map((c) => (light[c]?.[1] ? "0" : "1")).join("");
        matrix.push(top, bottom);
    }
    return matrix.slice(0, QR_SIZE);
}

function validLevel(level) {
    const n = Math.round(Number(level));
    return Number.isFinite(n) ? Math.min(254, Math.max(1, n)) : 127;
}

const server = await ServerNode.create({
    id: "mylinux-pc",
    network: { port: Number(options.port) },
    commissioning: { passcode: Number(options.passcode), discriminator: Number(options.discriminator) },
    productDescription: { name: "MyLinux", deviceType: AggregatorEndpoint.deviceType },
    basicInformation: {
        vendorName: "mylinux",
        vendorId: VendorId(TEST_VENDOR),
        nodeLabel: "MyLinux",
        productName: "Ponte do PC",
        productLabel: "Ponte do PC",
        productId: PRODUCT_ID,
        serialNumber: options.serial,
        uniqueId: `${options.serial}-id`,
        hardwareVersion: 1,
        hardwareVersionString: "1",
        softwareVersion: versionNumber(options.version),
        softwareVersionString: options.version,
    },
});

const aggregator = new Endpoint(AggregatorEndpoint, { id: "bridge" });
await server.add(aggregator);

const endpoints = new Map();

async function addDevice(device) {
    const dimmer = device.type === DIMMER;
    const type = (dimmer ? DimmableLightDevice : OnOffPlugInUnitDevice).with(BridgedDeviceBasicInformationServer);
    const name = String(device.name).slice(0, NAME_MAX);
    const endpoint = new Endpoint(type, {
        id: device.id,
        bridgedDeviceBasicInformation: {
            nodeLabel: name,
            productName: name,
            productLabel: name,
            serialNumber: `${options.serial}-${device.id}`,
            uniqueId: `${options.serial}-${device.id}-id`,
            reachable: true,
        },
    });
    await aggregator.add(endpoint);
    endpoints.set(device.id, { endpoint, device });
    const now = {
        bridgedDeviceBasicInformation: { nodeLabel: name, productName: name, productLabel: name },
        onOff: { onOff: Boolean(device.on) },
    };
    if (dimmer) now.levelControl = { currentLevel: validLevel(device.level) };
    await endpoint.set(now);

    endpoint.events.onOff.onOff$Changed.on((on, _before, context) => {
        if (context?.offline) return;
        emit({ event: "command", device: device.id, on });
        if (device.momentary && on) {
            setTimeout(() => {
                endpoint.setStateOf(type.behaviors.onOff, { onOff: false }).catch(() => {});
            }, MOMENTARY_MS);
        }
    });
    if (dimmer) {
        endpoint.events.levelControl.currentLevel$Changed.on((level, _before, context) => {
            if (context?.offline || level === null) return;
            emit({ event: "level", device: device.id, level });
        });
    }
}

for (const device of devices) {
    await addDevice(device);
}

function commissioning() {
    const { qrPairingCode, manualPairingCode } = server.state.commissioning.pairingCodes;
    const fabrics = Object.values(server.state.commissioning.fabrics ?? {}).map((f) => ({
        index: f.fabricIndex,
        label: f.label || "",
        vendor: Number(f.rootVendorId ?? 0),
    }));
    return {
        paired: server.lifecycle.isCommissioned,
        qr: qrPairingCode,
        qrMatrix: qrMatrix(qrPairingCode),
        code: manualPairingCode,
        fabrics,
    };
}

function emitCommissioning() {
    emit({ event: "commissioning", ...commissioning() });
}

server.lifecycle.commissioned.on(emitCommissioning);
server.lifecycle.decommissioned.on(emitCommissioning);
server.events.commissioning.fabricsChanged?.on(emitCommissioning);

async function applyOnOff(id, on) {
    const found = endpoints.get(id);
    if (!found || found.endpoint.state.onOff.onOff === on) return;
    try {
        await found.endpoint.set({ onOff: { onOff: Boolean(on) } });
    } catch (error) {
        emit({ event: "error", message: `não consegui atualizar ${id}: ${error.message}` });
    }
}

async function applyLevel(id, level) {
    const found = endpoints.get(id);
    if (!found || found.device.type !== DIMMER) return;
    if (found.endpoint.state.levelControl.currentLevel === validLevel(level)) return;
    try {
        await found.endpoint.set({ levelControl: { currentLevel: validLevel(level) } });
    } catch (error) {
        emit({ event: "error", message: `não consegui atualizar o nível de ${id}: ${error.message}` });
    }
}

const input = createInterface({ input: process.stdin });
input.on("line", async (line) => {
    let update;
    try {
        update = JSON.parse(line);
    } catch {
        return;
    }
    for (const [id, on] of Object.entries(update.state ?? {})) await applyOnOff(id, on);
    for (const [id, level] of Object.entries(update.level ?? {})) await applyLevel(id, level);
});
input.on("close", () => process.kill(process.pid, "SIGTERM"));

try {
    await server.start();
} catch (error) {
    emit({ event: "error", message: `a ponte não abriu: ${error.message}` });
    process.exit(1);
}
emit({ event: "ready", port: Number(options.port), ...commissioning() });
