import { expect, test } from "vitest";
import { filesIn, freeName } from "./files";

test("submitted files come apart where they were joined", () => {
  const code = "# file: network.tf\none\n\n# file: main.tf\ntwo\n";
  expect(filesIn(code)).toEqual([
    { name: "network.tf", text: "one" },
    { name: "main.tf", text: "two" },
  ]);
});

test("module and value files keep their place", () => {
  const code = "one\n\n# file: ../modules/store/main.tf\ntwo\n\n# file: terraform.tfvars\nthree\n";
  expect(filesIn(code).map((file) => file.name)).toEqual([
    "main.tf",
    "../modules/store/main.tf",
    "terraform.tfvars",
  ]);
});

test("settings that were set aside go back to the top", () => {
  expect(filesIn("one\n", "provider")).toEqual([{ name: "main.tf", text: "provider\n\none" }]);
});

test("a new file gets a name that is free", () => {
  expect(freeName([])).toBe("main.tf");
  expect(freeName(["main.tf", "more_2.tf"])).toBe("more_3.tf");
});
