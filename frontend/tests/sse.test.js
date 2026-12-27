import test from "node:test";
import assert from "node:assert/strict";
import { createSSEParser } from "../src/sse.js";

test("split chunks and CRLF", () => {
  const events=[];
  const push=createSSEParser((event,data)=>events.push([event,JSON.parse(data)]));
  push("event: rea");
  push("dy\r\ndata: {\"status\":\"connected\"}\r\n\r");
  push("\n: heartbeat\r\n\r\nevent: change\ndata: {\"topic\":\"alerts\"}\n\n");
  assert.deepEqual(events,[["ready",{status:"connected"}],["change",{topic:"alerts"}]]);
});

test("multiple data lines and comments", () => {
  const events=[];
  const push=createSSEParser((event,data)=>events.push([event,data]));
  push(": ignore\ndata: first\ndata: second\n\n");
  assert.deepEqual(events,[["message","first\nsecond"]]);
});

test("no dispatch before blank line", () => {
  const events=[];
  const push=createSSEParser((event,data)=>events.push([event,data]));
  push("event: change\ndata: partial\n");
  assert.equal(events.length,0);
  push("\n");
  assert.deepEqual(events,[["change","partial"]]);
});

test("oversized line and event rejected", () => {
  assert.throws(()=>createSSEParser(()=>{})("x".repeat(70000)),/too large/);
  const push=createSSEParser(()=>{});
  push("data: "+"x".repeat(40000)+"\n");
  assert.throws(()=>push("data: "+"x".repeat(40000)+"\n"),/too large/);
});
