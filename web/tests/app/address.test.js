import assert from "node:assert/strict";
import { test } from "node:test";

import { rightAddress } from "../../src/app/address.js";

const SCREENS = [/^#\/listing\/(\d+)$/, /^#\/profile(?:\/([a-z]+))?$/, /^(#\/?)?$/];

test("an address that is a screen is left alone", () => {
  for (const hash of ["", "#/", "#/listing/4", "#/profile", "#/profile/skills"]) {
    assert.equal(rightAddress(hash, SCREENS), hash);
  }
});

test("the profile's old address becomes the new one", () => {
  assert.equal(rightAddress("#/facts", SCREENS), "#/profile");
});

test("any other address becomes Roles", () => {
  for (const hash of ["#/nowhere", "#/listing/x", "#/facts/skills", "#/listing/4/more"]) {
    assert.equal(rightAddress(hash, SCREENS), "#/");
  }
});
