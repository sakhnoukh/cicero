from dataclasses import dataclass

from cicero.models import Mode


@dataclass(frozen=True)
class ProbeSpec:
    id: str
    name: str
    instruction: str


PROBES_BY_MODE: dict[Mode, dict[str, ProbeSpec]] = {
    "argument": {
        p.id: p for p in [
            ProbeSpec("hidden_premise", "Hidden premise", "Ask what unstated assumption must be true for the claim to hold."),
            ProbeSpec("definition_check", "Definition check", "Pick one loaded or vague term the speaker used and ask for a plain-language definition."),
            ProbeSpec("edge_case", "Edge case", "Present one concrete scenario where the speaker's rule breaks down and ask whether they still defend it."),
            ProbeSpec("steelman_check", "Steelman check", "Ask the speaker to state the strongest argument against their own position in two sentences."),
            ProbeSpec("compression_check", "Compression check", "Ask the speaker to state their core point in one sentence."),
        ]
    },
    "technical": {
        p.id: p for p in [
            ProbeSpec("jargon_ban", "Jargon ban", "Flag an abstract technical term the speaker used and ask them to explain the mechanism one layer down without using that word."),
            ProbeSpec("concrete_trace", "Concrete trace", "Ask the speaker to walk one specific input through the system from start to finish."),
            ProbeSpec("failure_mode", "Failure mode", "Ask what breaks first under high load, malformed input, or network failure."),
            ProbeSpec("tradeoff_check", "Tradeoff check", "Ask what the speaker gives up by choosing this design over a simpler alternative."),
            ProbeSpec("audience_shift", "Audience shift", "Ask the speaker to explain the same concept to a non-technical stakeholder in 30 seconds."),
        ]
    },
}


def coerce_probe(available_probes: list[str], chosen_probe: str) -> str:
    if not available_probes:
        raise ValueError("No probes are available.")
    return chosen_probe if chosen_probe in available_probes else available_probes[0]


def advance_probe_pool(
    mode: Mode, used_probes: list[str], available_probes: list[str], chosen_probe: str
) -> tuple[list[str], list[str]]:
    chosen_probe = coerce_probe(available_probes, chosen_probe)
    used = [*used_probes, chosen_probe]
    available = [probe for probe in available_probes if probe != chosen_probe]
    if not available:
        available = [probe for probe in PROBES_BY_MODE[mode] if probe != chosen_probe]
    return used, available
