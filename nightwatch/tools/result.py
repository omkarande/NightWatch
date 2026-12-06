"""What every tool returns. Callers never see a raised exception."""

from dataclasses import dataclass


@dataclass(frozen=True)
class ToolResult:
    ok: bool
    output: str

    def __str__(self) -> str:
        status = "ok" if self.ok else "error"
        return f"[{status}]\n{self.output}"
