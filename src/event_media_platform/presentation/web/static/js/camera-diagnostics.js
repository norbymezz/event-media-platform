(() => {
    const enabled =
        new URLSearchParams(window.location.search).get("camera-diagnostics") === "1";

    function readTrackData(track, methodName) {
        if (typeof track[methodName] !== "function") {
            return { available: false };
        }

        try {
            return {
                available: true,
                value: track[methodName]()
            };
        } catch (error) {
            return {
                available: true,
                error: String(error)
            };
        }
    }

    function inspectStream(stream) {
        if (!enabled) {
            return;
        }

        const tracks = stream.getTracks().map((track) => ({
            kind: track.kind,
            label: track.label,
            settings: readTrackData(track, "getSettings"),
            constraints: readTrackData(track, "getConstraints"),
            capabilities: readTrackData(track, "getCapabilities")
        }));

        console.groupCollapsed("[Camera diagnostics]");
        console.log({ tracks });
        console.groupEnd();
    }

    window.cameraDiagnostics = { inspectStream };
})();