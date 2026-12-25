import { afterEach, describe, expect, it, vi } from "vitest";

import liveJob from "@/test/conformance/model-with-live-job.json";
import withResult from "@/test/conformance/model-with-result.json";
import model from "@/test/conformance/model.json";
import demoImport from "@/test/conformance/refused-demo-import.json";
import duplicateMember from "@/test/conformance/refused-duplicate-member.json";
import emptyBlock from "@/test/conformance/refused-empty-block.json";
import emptyRepetition from "@/test/conformance/refused-empty-repetition.json";
import invalidName from "@/test/conformance/refused-invalid-name.json";
import notJson from "@/test/conformance/refused-not-json.json";
import stateSize from "@/test/conformance/refused-state-size.json";
import tooDeep from "@/test/conformance/refused-too-deep.json";
import tooLarge from "@/test/conformance/refused-too-large.json";
import tooManyBlocks from "@/test/conformance/refused-too-many-blocks.json";
import tooManyStates from "@/test/conformance/refused-too-many-states.json";
import tooManyTransitions from "@/test/conformance/refused-too-many-transitions.json";
import unsupportedFormat from "@/test/conformance/refused-unsupported-format.json";
import wrongShape from "@/test/conformance/refused-wrong-shape.json";

import type { ReferenceModel } from "./api";
import { casesHref, formsHref, importModel, inUseWords, refusalSentence } from "./conformance";

afterEach(() => vi.unstubAllGlobals());

const answer = (body: unknown, status: number) =>
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(JSON.stringify(body), { status })));

/** The inputs of the sentence function, one for each rule of the interface's table. */
const refusal = (rule: string, more: object = {}) =>
  refusalSentence({ type: "urn:pulse:problem:reference-model-not-valid", rule, ...more });

describe("a refused document", () => {
  it("says each rule with its limit, count and position", () => {
    const position = "/model/sequence/1";
    expect(refusal("not_json")).toBe("This is not a JSON document.");
    expect(refusal("duplicate_member", { position })).toBe("An object at /model/sequence/1 has the same member twice.");
    expect(refusal("wrong_shape", { position })).toBe("The object at /model/sequence/1 is not a block of the format.");
    expect(refusal("unsupported_format", { position })).toBe(
      "This is not a Pulse process model of format version 1.",
    );
    expect(refusal("invalid_name", { position, limit: 4096 })).toBe(
      "A name at /model/sequence/1 is empty, too long (limit 4,096 characters) or holds a character that cannot be stored.",
    );
    expect(refusal("too_many_blocks", { count: 1001, limit: 1000 })).toBe(
      "The model has 1,001 blocks; the limit is 1,000.",
    );
    expect(refusal("too_deep", { limit: 32 })).toBe("Blocks nest deeper than the limit of 32.");
    expect(refusal("empty_repetition", { position })).toBe(
      "The repetition at /model/sequence/1 repeats something that may be empty. Write it as an optional repetition.",
    );
  });

  it("follows exceeded for the last rule, and stays neutral for a value it does not know", () => {
    expect(refusal("too_many_states", { exceeded: "transitions", limit: 200000 })).toBe(
      "The model is too large to build: it needs more than 200,000 links between its states. " +
        "Parallel blocks and long choices multiply them.",
    );
    expect(refusal("too_many_states", { exceeded: "something_new", limit: 7 })).toBe(
      "The model is too large to build: a limit of 7 was passed.",
    );
    expect(refusal("a_rule_of_tomorrow")).toBe("This document is not accepted as a reference model.");
  });

  it("names the top of the document where the position is empty", () => {
    expect(refusal("duplicate_member", { position: "" })).toBe(
      "An object at the top of the document has the same member twice.",
    );
  });

  it.each([
    [notJson, "This is not a JSON document."],
    [duplicateMember, "An object at /model/sequence/1 has the same member twice."],
    [wrongShape, "The object at /model is not a block of the format."],
    [unsupportedFormat, "This is not a Pulse process model of format version 1."],
    [invalidName, "A name at /name is empty, too long (limit 200 characters) or holds a character that cannot be stored."],
    [tooManyBlocks, "The model has 4 blocks; the limit is 3."],
    [tooDeep, "Blocks nest deeper than the limit of 2."],
    [emptyRepetition, "The repetition at /model repeats something that may be empty. Write it as an optional repetition."],
    [
      tooManyTransitions,
      "The model is too large to build: it needs more than 40 links between its states. " +
        "Parallel blocks and long choices multiply them.",
    ],
    [
      stateSize,
      "The model is too large to build: one of its states would hold more than 2,000 activities. " +
        "Parallel branches that begin with the same activity multiply them, and so does a repetition inside a repetition.",
    ],
  ])("reads the recorded refusal %#", (body, sentence) => {
    expect(refusalSentence(body)).toBe(sentence);
  });

  it("reads the recorded refusals of the platform and of the first rules", () => {
    expect(refusalSentence(emptyBlock)).toBe("The block at /model/sequence/1 has no part.");
    expect(refusalSentence(tooManyStates)).toBe(
      "The model is too large to build: it needs more than 10,000 states. Parallel blocks multiply them.",
    );
    expect(refusalSentence(tooLarge)).toBe(
      "The document is too large to import. This endpoint accepts at most 262144 bytes.",
    );
  });
});

describe("importing a model", () => {
  it("sends the document as written and returns the stored model", async () => {
    answer(model, 201);
    const outcome = await importModel('{"format": "x"}');
    expect(outcome).toEqual({ kind: "ok", model });
    const [path, init] = vi.mocked(fetch).mock.calls[0]!;
    expect(path).toBe("/api/v1/reference-models");
    expect(init).toMatchObject({ method: "POST", body: '{"format": "x"}' });
  });

  it("returns the sentence of a refusal", async () => {
    answer(emptyBlock, 422);
    expect(await importModel("{}")).toEqual({ kind: "refused", sentence: "The block at /model/sequence/1 has no part." });
  });

  it("says that the demo refuses it", async () => {
    answer(demoImport, demoImport.status);
    expect(await importModel("{}")).toEqual({ kind: "refused", sentence: "This demo shows prepared results only" });
  });

  it("says that the request could not be sent", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("offline")));
    expect(await importModel("{}")).toEqual({ kind: "refused", sentence: "The request could not be sent." });
  });
});

describe("why a model stays", () => {
  const RESULTS =
    "This model has 1 result. A result leaves only with its dataset, so the model cannot be deleted before them.";
  const LIVE = "A check against this model is waiting or running, so the model cannot be deleted yet.";

  it("says which names it, the results first", () => {
    expect(inUseWords(withResult as ReferenceModel)).toEqual([RESULTS]);
    expect(inUseWords(liveJob as ReferenceModel)).toEqual([LIVE]);
    expect(inUseWords({ ...(withResult as ReferenceModel), live_jobs: 1 })).toEqual([RESULTS, LIVE]);
  });
});

describe("addresses", () => {
  it("writes the narrowing of a list, and of the forms of the result page", () => {
    expect(casesHref("r")).toBe("/conformance/r/cases");
    expect(casesHref("r", { verdict: "deviating", may_be_incomplete: false })).toBe(
      "/conformance/r/cases?verdict=deviating&may_be_incomplete=false",
    );
    expect(formsHref("r", { reason: "limit", limit_scope: "form" })).toBe(
      "/conformance/r?reason=limit&limit_scope=form#forms",
    );
  });
});
