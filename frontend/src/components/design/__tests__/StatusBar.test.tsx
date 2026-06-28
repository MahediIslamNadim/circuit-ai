import { describe, it, expect } from "vitest";
import { render, screen } from "@testing-library/react";
import StatusBar from "../StatusBar";

describe("StatusBar", () => {
  it("renders operational status when not loading", () => {
    render(<StatusBar result={null} loading={false} error="" activeTab="Schematic" cursor={null} />);
    expect(screen.getByText(/Idle/i)).toBeTruthy();
  });

  it("renders loading indicator when loading", () => {
    render(<StatusBar result={null} loading={true} error="" activeTab="Schematic" cursor={null} />);
    expect(screen.getByText(/Generating/i)).toBeTruthy();
  });

  it("shows cursor coordinates when provided", () => {
    render(
      <StatusBar
        result={null}
        loading={false}
        error=""
        activeTab="Schematic"
        cursor={{ x: 150, y: 200, unit: "px" }}
      />
    );
    expect(screen.getByText(/150/)).toBeTruthy();
    expect(screen.getByText(/200/)).toBeTruthy();
  });

  it("shows component count from result", () => {
    render(
      <StatusBar
        result={{ components: [{ part_number: "U1" }, { part_number: "R1" }] }}
        loading={false}
        error=""
        activeTab="Schematic"
        cursor={null}
      />
    );
    expect(screen.getByText(/2 parts/i)).toBeTruthy();
  });
});
