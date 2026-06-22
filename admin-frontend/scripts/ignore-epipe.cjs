"use strict";

function isBrokenPipeError(error) {
  return Boolean(error && typeof error === "object" && error.code === "EPIPE");
}

function installEpipeGuard(stream = process.stderr) {
  if (!stream || typeof stream.on !== "function") return;
  if (stream.__jincheguanEpipeGuardInstalled) return;

  Object.defineProperty(stream, "__jincheguanEpipeGuardInstalled", {
    value: true,
    configurable: false,
    enumerable: false,
  });

  stream.on("error", (error) => {
    if (isBrokenPipeError(error)) return;
    throw error;
  });
}

installEpipeGuard(process.stdout);
installEpipeGuard(process.stderr);

module.exports = {
  installEpipeGuard,
  isBrokenPipeError,
};
