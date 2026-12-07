// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";

import { DEMO_CASES } from "../demo";
import { PhotoInput } from "./PhotoInput";

afterEach(() => {
  cleanup();
});

test("PhotoInput renders 6 demo thumbnails, file inputs, slow-CPU notice, and location prompt", () => {
  const onSubmitZip = vi.fn();
  const onSkipLocation = vi.fn();

  render(
    <PhotoInput
      demoCases={DEMO_CASES}
      activeDemoId={DEMO_CASES[0].id}
      previewUrl={DEMO_CASES[0].photo}
      previewLabel="Pothole Repair"
      previewCaption={DEMO_CASES[0].caption}
      location={null}
      showLocationPrompt={true}
      isClassifying={true}
      slowClassify={true}
      uploadError={null}
      onSelectDemo={vi.fn()}
      onSelectFile={vi.fn()}
      onRetryClassify={vi.fn()}
      onShareGeolocation={vi.fn()}
      onSubmitZip={onSubmitZip}
      onSkipLocation={onSkipLocation}
    />,
  );

  expect(screen.getAllByRole("button", { pressed: true })).toHaveLength(1);
  expect(screen.getByLabelText("Take a photo with your camera").getAttribute("capture")).toBe(
    "environment",
  );
  expect(screen.getByText(/Still working — the model runs on CPU/)).toBeTruthy();

  const zipInput = screen.getByLabelText("Philadelphia ZIP code");
  fireEvent.change(zipInput, { target: { value: "abc" } });
  fireEvent.click(screen.getByRole("button", { name: "Check ZIP" }));
  expect(screen.getByText("Enter a 5-digit Philadelphia ZIP code.")).toBeTruthy();
  expect(onSubmitZip).not.toHaveBeenCalled();

  fireEvent.change(zipInput, { target: { value: "19143" } });
  fireEvent.click(screen.getByRole("button", { name: "Check ZIP" }));
  expect(onSubmitZip).toHaveBeenCalledWith("19143");

  fireEvent.click(screen.getByRole("button", { name: "Skip" }));
  expect(onSkipLocation).toHaveBeenCalledTimes(1);
});
