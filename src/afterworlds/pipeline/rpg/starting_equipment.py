"""Starting equipment and funds at creation -- CRD Issue 15d (#231) M2.

"Your background and class both provide starting equipment. Any coins that
you gain at this step can be immediately spent on equipment from
'Equipment.'" (``character-creation.md``:179). The initial class and the
background each offer options (A, B, ...) of items and Gold Pieces
(``starting_equipment``); a purchase is priced only by a fixed cost in a
typed price table (``gear_catalogue`` on any ``equipment.*`` record) at the
typed Coin Values rates (``coin_values``). What may be bought is the
GameMaster's call (:849): the purchase the candidate states is that call;
code offers no shop. A pack whose contents are typed (``pack_contents``) is
held as those contents, never as both. More than the standard equipment is
the GameMaster's separate, stated grant (:func:`grants`, :847), shown to
the Sojourner before Accept.

Nothing is inferred and nothing is invented: a source that types no
starting equipment (all of C27) is not judged, and a choice naming one is
refused. An item whose price is not typed (in inc8: weapons, armor, tools;
the varying rows) is refused by name. The derived holdings are created by
the existing holdings service, which checks each identity again. Only a new
character's Accept or a companion's bind creates them: a stored character
never gains starting equipment retroactively.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from fractions import Fraction
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from afterworlds.ingestion.mechanical.representation import (
    CoinValuesFact,
    GearCatalogueFact,
    PackContentsFact,
    StartingEquipmentFact,
    ToolVariant,
)
from afterworlds.models.dnd5e_state import Dnd5eCharacterState
from afterworlds.services.dnd5e_state.authority import AuthorityIndex
from afterworlds.services.dnd5e_state.holdings import item_identity_failure

FIELD = "starting_equipment"
GRANTS = "gamemaster_grants"
COINS = ("equipment.coins", "coin_values")
SHIELD = "equipment.armor.shield"


class ItemRef(BaseModel):
    """An item as the holdings store it: a record, or one of its components."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    record_key: str = Field(min_length=1, max_length=200)
    component_key: str | None = Field(default=None, min_length=1, max_length=200)


class Purchase(ItemRef):
    quantity: int = Field(default=1, ge=1, le=999)
    #: The kind of a tool priced per kind (a Gaming Set of dice).
    tool_variant: ToolVariant | None = None

    def grant(self, equipped: bool = False) -> Grant:
        """The holding: a tool of a kind keeps its own component, as the
        holdings' tool checks read it (as for a chosen tool)."""
        own = self.record_key.rsplit(".", 1)[-1]
        component = (
            self.component_key or own
            if self.tool_variant
            else _own(self.record_key, self.component_key)
        )
        return Grant(
            self.record_key, component, self.quantity, equipped, self.tool_variant
        )

    def price_key(self) -> tuple[str, str | None, str | None]:
        variant = self.tool_variant.value if self.tool_variant else None
        return (self.record_key, _own(self.record_key, self.component_key), variant)


class StartingEquipment(BaseModel):
    """The recorded choice: one option label per source (the initial class's
    and the background's record key), the items bought with the coins, and
    which held items are worn or wielded from the start (at most one suit of
    armor and one Shield, ``equipment.md``:602)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    options: dict[str, str]
    purchases: tuple[Purchase, ...] = ()
    equipped: tuple[ItemRef, ...] = ()


class GrantItem(Purchase):
    """A granted item, worn or wielded from the start when *equipped*."""

    equipped: bool = False


class GamemasterGrant(BaseModel):
    """More than the standard starting equipment, by the GameMaster's call
    ("The GM decides whether your character starts with more than the
    standard equipment", ``character-creation.md``:847): the reason stated,
    the items and Gold Pieces given, and the recipient (stamped by code)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    reason: str = Field(min_length=1, max_length=500, pattern=r"\S")
    items: tuple[GrantItem, ...] = ()
    gold_pieces: int = Field(default=0, ge=0, le=1_000_000)
    recipient: str | None = Field(default=None, max_length=200)

    @model_validator(mode="after")
    def _gives(self) -> GamemasterGrant:
        if not self.items and not self.gold_pieces:
            raise ValueError("a grant gives at least one item or some Gold Pieces")
        return self


@dataclass(frozen=True)
class Grant:
    """One holding to create."""

    record_key: str
    component_key: str | None
    quantity: int
    equipped: bool = False
    tool_variant: ToolVariant | None = None

    @property
    def ref(self) -> tuple[str, str | None]:
        return (self.record_key, self.component_key)


@dataclass(frozen=True)
class Judged:
    problems: tuple[str, ...]
    grants: tuple[Grant, ...]
    #: The coins left after purchases, in Gold Pieces; ``None`` if unjudged.
    funds_gp: Fraction | None


def _family(
    index: AuthorityIndex, record: str, component: str, family: type
) -> list[Any]:
    found = index.record(record)
    return [
        f.fact
        for c in (found.components if found is not None else ())
        if c.semantic_key == component
        for f in c.facts
        if isinstance(f.fact, family)
    ]


def _packages(index: AuthorityIndex, record: str) -> Any | None:
    found = index.record(record)
    facts = [
        f.fact
        for c in (found.components if found is not None else ())
        for f in c.facts
        if isinstance(f.fact, StartingEquipmentFact)
    ]
    return facts[0] if len(facts) == 1 else None


def sources(state: Dnd5eCharacterState) -> tuple[str, ...]:
    """The initial class and the background (``level_history`` names the
    initial class first; a single-class sheet without it names its class)."""
    classes = state.classes or ()
    initial = (
        state.level_history[0]
        if state.level_history
        else (classes[0].class_record_key if len(classes) == 1 else None)
    )
    background = state.background.record_key if state.background else None
    return tuple(s for s in (initial, background) if s)


def typed(index: AuthorityIndex, state: Dnd5eCharacterState) -> dict[str, Any]:
    """Each source of *state* with its typed starting equipment; empty unless
    *index* types every source (the funds and holdings are the sum of both:
    half of them is never judged as the whole)."""
    wanted = sources(state)
    found = {s: fact for s in wanted if (fact := _packages(index, s)) is not None}
    return found if len(found) == len(wanted) else {}


def _name(ref: Any) -> str:
    return str(ref.record_key).rsplit(".", 1)[-1].replace("_", " ").title()


def describe(index: AuthorityIndex, state: Dnd5eCharacterState) -> list[str]:
    """One line per typed source: its options, for the GameMaster to ask."""
    out = []
    for source, fact in typed(index, state).items():
        parts = []
        for option in fact.options:
            items = [
                f"{i.quantity} x "
                + " or ".join(_name(r) for r in i.any_of)
                + (
                    " (the tool chosen for its proficiency)"
                    if i.as_chosen_tool_proficiency
                    else ""
                )
                + (f" ({i.detail})" if i.detail else "")
                for i in option.items
            ]
            parts.append(
                f"{option.label}: " + ", ".join([*items, f"{option.gold_pieces} GP"])
            )
        out.append(f"{source}: " + "; ".join(parts))
    return out


def _own(record: str, component: str | None) -> str | None:
    """The holdings' key: a whole-record item names no component."""
    return None if component == record.rsplit(".", 1)[-1] else component


def _rates(index: AuthorityIndex) -> dict[str, Fraction] | None:
    facts = _family(index, *COINS, CoinValuesFact)
    if len(facts) != 1:
        return None
    return {
        str(r.coin): Fraction(r.value_gp.numerator, r.value_gp.denominator)
        for r in facts[0].rows
    }


def _prices(index: AuthorityIndex) -> dict[tuple[str, str | None, str | None], Any]:
    """Every typed price row on an ``equipment.*`` record (the Adventuring
    Gear table and, where typed, the weapon, armor and tool tables), by item
    and tool kind (a kind's own rows; its header row has no cost). An item
    two rows price maps to ``None``: refused, never resolved by picking."""
    rows: dict[tuple[str, str | None, str | None], Any] = {}
    for key in sorted(k for k in index.records if k.startswith("equipment.")):
        for component in index.records[key].components:
            for ef in component.facts:
                fact: Any = ef.fact
                if not isinstance(fact, GearCatalogueFact):
                    continue
                for r in fact.rows:
                    if r.component is None:
                        continue
                    variant = getattr(r, "variant", None)
                    ref = (
                        r.component.record_key,
                        _own(r.component.record_key, r.component.component_key),
                        None if variant is None else str(variant),
                    )
                    rows[ref] = None if ref in rows else r
    return rows


def _unpack(
    index: AuthorityIndex, grants: Iterable[Grant], problems: list[str]
) -> list[Grant]:
    """A pack whose own component types its contents (``pack_contents``) is
    granted as those contents, times its quantity, not as a pack row: its
    Rope or Rations are then holdings of their own, spent like any other and
    never held twice. A pack with no typed contents stays one item."""
    out: list[Grant] = []
    for g in grants:
        own = g.component_key or g.record_key.rsplit(".", 1)[-1]
        facts = _family(index, g.record_key, own, PackContentsFact)
        if not facts or g.tool_variant is not None:
            out.append(g)
        elif len(facts) > 1:
            problems.append(f"{FIELD}: {g.record_key} types its contents twice")
        else:
            out += [
                Grant(
                    c.component.record_key,
                    _own(c.component.record_key, c.component.component_key),
                    int(c.quantity) * g.quantity,
                )
                for c in facts[0].contents
            ]
    return out


def _chosen_tool(state: Dnd5eCharacterState, source: str) -> list[Any]:
    return [g for g in state.tool_proficiencies or () if g.source.record_key == source]


def _merge(grants: Iterable[Grant]) -> tuple[Grant, ...]:
    merged: dict[tuple[str, str | None, ToolVariant | None, bool], int] = {}
    for g in grants:
        key = (g.record_key, g.component_key, g.tool_variant, g.equipped)
        merged[key] = merged.get(key, 0) + g.quantity
    return tuple(
        Grant(record, component, quantity, worn, variant)
        for (record, component, variant, worn), quantity in merged.items()
    )


def wear_problems(grants: Iterable[Grant]) -> list[str]:
    """ "A creature can wear only one suit of armor at a time and wield only
    one Shield at a time" (``equipment.md``:602), over *grants* worn."""
    worn = [g for g in grants if g.equipped]
    armor = sum(
        g.quantity
        for g in worn
        if g.record_key.startswith("equipment.armor.") and g.record_key != SHIELD
    )
    shields = sum(g.quantity for g in worn if g.record_key == SHIELD)
    return [
        f"{FIELD}: a creature can wear only one suit of armor at a time and wield "
        f"only one Shield at a time (equipment.md:602); {n} {what} are equipped"
        for n, what in ((armor, "suits of armor"), (shields, "Shields"))
        if n > 1
    ]


def worn_together(standard: Judged, extra: Judged) -> list[str]:
    """:func:`wear_problems` across the standard equipment and the
    GameMaster's grants, each already judged alone."""
    both = (standard.grants, extra.grants)
    if not all(any(g.equipped for g in side) for side in both):
        return []
    return wear_problems((*standard.grants, *extra.grants))


def judge(
    index: AuthorityIndex,
    state: Dnd5eCharacterState,
    recorded: dict[str, Any] | None,
    *,
    ask: bool,
    gamemaster: bool = False,
    extra_gp: int = 0,
) -> Judged:
    """The starting equipment *recorded* for *state*: its problems, the
    holdings it gives and the coins it leaves. *ask*: a build that must
    state it where it is typed (a new GM-led build, a companion's bind);
    *gamemaster*: the choice is the GameMaster's own (a companion);
    *extra_gp*: Gold Pieces the GameMaster grants on top (:func:`grants`),
    which the sheet's currency must also hold."""
    offered = typed(index, state)
    if recorded is None:
        if ask and offered:
            return Judged(
                (
                    (
                        f"{FIELD}: choose the companion's starting-equipment option "
                        "from each source and anything it buys with the coins, and "
                        "state its holdings to match ("
                        if gamemaster
                        else f"{FIELD}: ask the Sojourner which starting-equipment "
                        "option they take from each source, and anything they buy "
                        "with the coins, and record it; it is never inferred ("
                    )
                    + " | ".join(describe(index, state))
                    + ")",
                ),
                (),
                None,
            )
        return Judged((), (), None)
    try:
        choice = StartingEquipment.model_validate(recorded)
    except ValidationError as exc:
        return Judged(
            tuple(
                f"invalid at {FIELD}.{'.'.join(str(p) for p in e['loc'])}: {e['msg']}"
                for e in exc.errors()[:10]
            ),
            (),
            None,
        )
    if not offered:
        return Judged(
            (
                f"{FIELD}: this Rules Package does not type the starting equipment "
                "of both this character's initial class and its background; "
                "leave it out",
            ),
            (),
            None,
        )
    problems: list[str] = []
    grants: list[Grant] = []
    gold = 0
    for source in choice.options.keys() - offered.keys():
        problems.append(
            f"{FIELD}: {source} is not a source of this character's typed starting "
            "equipment (its initial class and its background)"
        )
    for source, fact in offered.items():
        label = choice.options.get(source)
        if label is None:
            problems.append(
                f"{FIELD}: choose {source}'s option ("
                + ", ".join(str(o.label) for o in fact.options)
                + ")"
            )
            continue
        option = next((o for o in fact.options if o.label == label), None)
        if option is None:
            problems.append(f"{FIELD}: {source} has no option {label!r}")
            continue
        gold += int(option.gold_pieces)
        for item in option.items:
            if item.as_chosen_tool_proficiency:
                held = _chosen_tool(state, source)
                if len(held) != 1:
                    problems.append(
                        f"{FIELD}: {source} option {label} gives the tool chosen for "
                        f"its proficiency; the sheet records {len(held)} tool "
                        f"proficiencies from {source}"
                    )
                    continue
                tool = held[0]
                # A kind is typed on the tool's own component, so a held
                # kind names it (as the holdings' tool checks read it).
                own = tool.record_key.rsplit(".", 1)[-1]
                grants.append(
                    Grant(
                        tool.record_key,
                        (
                            tool.component_key or own
                            if tool.variant
                            else _own(tool.record_key, tool.component_key)
                        ),
                        int(item.quantity),
                        tool_variant=tool.variant,
                    )
                )
            elif len(item.any_of) == 1:
                ref = item.any_of[0]
                grants.append(
                    Grant(
                        ref.record_key,
                        _own(ref.record_key, ref.component_key),
                        int(item.quantity),
                    )
                )
            else:  # no package types an untied either-or; never guessed
                problems.append(
                    f"{FIELD}: {source} option {label} leaves an item choice this "
                    "Rules Package does not type"
                )
    spent = Fraction(0)
    for bought in choice.purchases:
        cost, problem = price(index, bought, "at creation")
        if cost is None:
            problems.append(f"{FIELD}: {problem}")
            continue
        spent += cost
        grants.append(bought.grant())
    funds = gold - spent
    if funds < 0:
        problems.append(
            f"{FIELD}: the purchases cost {_gp(spent)} GP, more than the {gold} GP "
            "the chosen options give"
        )
    merged = _merge(_unpack(index, grants, problems))
    for g in merged:
        if failure := item_identity_failure(
            index, g.record_key, g.component_key, None, g.tool_variant
        ):
            problems.append(f"{FIELD}: {failure}")
    holding = {g.ref for g in merged}
    worn = set()
    for ref in choice.equipped:
        key = (ref.record_key, _own(ref.record_key, ref.component_key))
        if key not in holding:
            problems.append(
                f"{FIELD}: {ref.record_key} is equipped but not among the starting "
                "holdings"
            )
        worn.add(key)
    out = _singles(merged, worn)
    problems += wear_problems(out)
    if not problems and state.currency is not None:
        rates = _rates(index)
        if rates is None:
            problems.append(
                f"{FIELD}: Coin Values are not typed, so funds cannot be judged"
            )
        elif (have := _value(state.currency, rates)) != funds + extra_gp:
            problems.append(
                f"currency: worth {_gp(have)} GP, but the starting equipment leaves "
                f"{_gp(funds + extra_gp)} GP ({gold} GP from the chosen options, "
                f"{_gp(spent)} GP spent"
                + (f", {extra_gp} GP granted by the GameMaster" if extra_gp else "")
                + ")"
            )
    return Judged(tuple(problems), out if not problems else (), funds)


def _singles(
    merged: Iterable[Grant], worn: set[tuple[str, str | None]]
) -> tuple[Grant, ...]:
    """A weapon is one instance each: hand facts name each wielded item once
    (``hands.held``), so two daggers in two hands are two items. Other gear
    stays stacked (ammunition spends its quantity)."""
    return tuple(
        Grant(
            g.record_key,
            g.component_key,
            n,
            g.equipped or g.ref in worn,
            g.tool_variant,
        )
        for g in merged
        for n in (
            (1,) * g.quantity
            if g.record_key.startswith("equipment.weapons.")
            else (g.quantity,)
        )
    )


def grants(
    index: AuthorityIndex, recorded: list[dict[str, Any]] | None, recipient: str
) -> tuple[Judged, list[dict[str, Any]]]:
    """The GameMaster's grants *recorded* for *recipient*, on top of the
    standard starting equipment: their problems, the holdings they give
    (worn where stated; a typed pack as its contents), their Gold Pieces
    (``funds_gp``), and the evidence to keep: each grant as stated, with the
    recipient stamped by code. A grant naming another recipient is refused.
    Nothing is derived from the Starting Equipment at Higher Levels table
    (:847-879): it is a guide for the GameMaster, never an entitlement."""
    problems: list[str] = []
    items: list[Grant] = []
    evidence: list[dict[str, Any]] = []
    gold = 0
    for n, raw in enumerate(recorded or ()):
        try:
            grant = GamemasterGrant.model_validate(raw)
        except ValidationError as exc:
            problems += [
                f"invalid at {GRANTS}.{n}.{'.'.join(str(p) for p in e['loc'])}: "
                f"{e['msg']}"
                for e in exc.errors()[:10]
            ]
            continue
        if grant.recipient not in (None, recipient):
            problems.append(
                f"{GRANTS}.{n}: granted to {grant.recipient!r}, but this candidate "
                f"is {recipient!r}"
            )
            continue
        gold += grant.gold_pieces
        items += [i.grant(i.equipped) for i in grant.items]
        evidence.append(
            grant.model_copy(update={"recipient": recipient}).model_dump(mode="json")
        )
    merged = _merge(_unpack(index, items, problems))
    for g in merged:
        if failure := item_identity_failure(
            index, g.record_key, g.component_key, None, g.tool_variant
        ):
            problems.append(f"{GRANTS}: {failure}")
    out = _singles(merged, set())
    problems += wear_problems(out)
    return Judged(tuple(problems), out if not problems else (), Fraction(gold)), (
        evidence
    )


def price(
    index: AuthorityIndex, bought: Purchase, where: str
) -> tuple[Fraction | None, str]:
    """The table price of *bought* in Gold Pieces, or ``None`` and why: one
    typed row with a fixed cost, its coin's Coin Values rate, and whole
    bundles where a row prices one (the Ammunition table's ``amount``:
    Arrows, 20 for 1 GP). Shared by creation and play (#231 M2 gear)."""
    ref = bought.price_key()
    prices = _prices(index)
    row = prices.get(ref)
    named = (
        bought.record_key
        + (f"/{bought.component_key}" if bought.component_key else "")
        + (f" ({ref[2]})" if ref[2] else "")
    )
    if ref in prices and row is None:
        return None, (
            f"{named} is priced by more than one typed row, so it cannot be "
            f"bought {where} here"
        )
    if row is None or row.cost is None or row.cost_varies:
        return None, (
            f"{named} has no fixed price in the typed Adventuring Gear, weapon, "
            f"armor or tool tables, so it cannot be bought {where} here"
        )
    rate = (_rates(index) or {}).get(str(row.cost.currency))
    if rate is None:
        return None, f"the Coin Values rate of {row.cost.currency} is not typed"
    bundle = int(getattr(row, "amount", None) or 1)
    if bought.quantity % bundle:
        return None, (
            f"{named} is sold {bundle} at a time; {bought.quantity} is not a "
            "whole number of those"
        )
    return int(row.cost.amount) * rate * Fraction(bought.quantity, bundle), ""


def value(currency: dict[Any, int], index: AuthorityIndex) -> Fraction | None:
    """*currency*'s worth in Gold Pieces by the typed Coin Values, or
    ``None`` when a rate is untyped."""
    rates = _rates(index)
    return None if rates is None else _value(currency, rates)


def _value(currency: dict[Any, int], rates: dict[str, Fraction]) -> Fraction | None:
    total = Fraction(0)
    for coin, amount in currency.items():
        rate = rates.get(str(getattr(coin, "value", coin)))
        if rate is None:
            return None
        total += rate * amount
    return total


def _gp(value: Fraction | None) -> str:
    if value is None:
        return "an unpriced amount of"
    return str(value.numerator) if value.denominator == 1 else f"{float(value):g}"


def holdings_problems(grants: tuple[Grant, ...], holdings: Iterable[Any]) -> list[str]:
    """Why the stated *holdings* (``record_key``, ``component_key``,
    ``quantity``, ``equipped``) are not exactly *grants*."""
    want: dict[tuple[str, str | None, bool], int] = {}
    for g in grants:
        key = (g.record_key, _own(g.record_key, g.component_key), g.equipped)
        want[key] = want.get(key, 0) + g.quantity
    have: dict[tuple[str, str | None, bool], int] = {}
    for h in holdings:
        key = (h.record_key, _own(h.record_key, h.component_key), h.equipped)
        have[key] = have.get(key, 0) + h.quantity
    if want == have:
        return []
    return [
        "holdings: a companion's starting holdings are exactly its starting "
        "equipment and purchases; "
        + "; ".join(
            f"{r}{'/' + c if c else ''}{' (equipped)' if e else ''}: stated "
            f"{have.get((r, c, e), 0)}, expected {want.get((r, c, e), 0)}"
            for r, c, e in sorted(
                want.keys() | have.keys(), key=lambda k: (k[0], k[1] or "", k[2])
            )
            if have.get((r, c, e), 0) != want.get((r, c, e), 0)
        )
    ]


__all__ = [
    "FIELD",
    "GRANTS",
    "GamemasterGrant",
    "Grant",
    "GrantItem",
    "ItemRef",
    "Judged",
    "Purchase",
    "StartingEquipment",
    "describe",
    "grants",
    "holdings_problems",
    "judge",
    "sources",
    "typed",
    "wear_problems",
    "worn_together",
]
