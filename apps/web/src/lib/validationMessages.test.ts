import { expect, test } from "vitest";

import { installValidationMessages } from "./validationMessages";

test("ô bắt buộc còn trống báo bằng tiếng Việt, nhập xong thì hết báo", () => {
  installValidationMessages();
  document.body.innerHTML = '<form><input required /><input type="file" required /></form>';
  const [text, file] = [...document.querySelectorAll("input")];
  expect(text!.checkValidity()).toBe(false);
  expect(text!.validationMessage).toBe("Hãy điền ô này.");
  expect(file!.checkValidity()).toBe(false);
  expect(file!.validationMessage).toBe("Hãy chọn file.");

  text!.value = "Bài 05";
  text!.dispatchEvent(new Event("input", { bubbles: true }));
  expect(text!.checkValidity()).toBe(true);
});
