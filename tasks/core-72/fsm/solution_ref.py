class StateMachine:
    def __init__(
        self,
        initial: str,
        transitions: dict[tuple[str, str], str],
        on_invalid: str = "raise",
    ) -> None:
        if on_invalid not in ("raise", "ignore"):
            raise ValueError("on_invalid must be 'raise' or 'ignore'")
        self._state = initial
        self._transitions = dict(transitions)
        self._on_invalid = on_invalid

    @property
    def state(self) -> str:
        return self._state

    def step(self, event: str) -> str:
        s = self._state
        for key in ((s, event), (s, "*"), ("*", event), ("*", "*")):
            if key in self._transitions:
                self._state = self._transitions[key]
                return self._state
        if self._on_invalid == "raise":
            raise ValueError(f"invalid transition ({s!r}, {event!r})")
        return self._state

    def run(self, events: list[str]) -> list[str]:
        trace = [self._state]
        for ev in events:
            trace.append(self.step(ev))
        return trace
