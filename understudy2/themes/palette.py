from dataclasses import dataclass, fields
import re


@dataclass(frozen=True)
class ThemePalette:
    background: str
    panel: str
    raised: str
    text: str
    muted: str
    gold: str
    turquoise: str
    emerald: str
    sapphire: str
    disabled: str

    def __post_init__(self) -> None:
        for field in fields(self):
            if not re.fullmatch(r'#[0-9a-fA-F]{6}', getattr(self, field.name)):
                raise ValueError(f'Invalid color: {field.name}')
