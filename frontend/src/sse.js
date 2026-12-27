// A bounded streaming parser. Network chunks may split a line or a UTF-8
// character; TextDecoder(stream:true) is used by the caller.
export function createSSEParser(onEvent) {
  let buffer = "";
  let event = "";
  let data = [];
  let dataLength = 0;
  const limit = 64 * 1024;
  return function push(chunk) {
    buffer += chunk;
    let end;
    while ((end = buffer.indexOf("\n")) !== -1) {
      let line = buffer.slice(0,end);
      buffer = buffer.slice(end+1);
      if (line.endsWith("\r")) line = line.slice(0,-1);
      if (line.length > limit) throw new Error("SSE line too large");
      if (line === "") {
        if (data.length) onEvent(event || "message", data.join("\n"));
        event = "";
        data = [];
        dataLength = 0;
      } else if (!line.startsWith(":")) {
        const colon = line.indexOf(":");
        const field = colon === -1 ? line : line.slice(0,colon);
        let value = colon === -1 ? "" : line.slice(colon+1);
        if (value.startsWith(" ")) value = value.slice(1);
        if (field === "event") event = value;
        if (field === "data") {
          dataLength += value.length + 1;
          if (dataLength > limit) throw new Error("SSE event too large");
          data.push(value);
        }
      }
    }
    if (buffer.length > limit) throw new Error("SSE buffer too large");
  };
}
