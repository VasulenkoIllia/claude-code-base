# Typing that passes strict mode without suppressions

For a project whose type checker runs in strict mode (pyright `typeCheckingMode = "strict"`, or the project's mypy in strict). The project takes precedence. A suppression stays the last resort with its rule and its reason; the idioms below remove most reasons for one.

## Parameters and containers

- A parameter that is only read is `Mapping[K, V]`, `Sequence[T]`, `Collection[T]` or `Iterable[T]`; `dict` and `list` only when the function changes the argument. `list` and `dict` are invariant (`list[int]` is not a `list[int | str]`): a copy or a suppression made only to pass an argument means the parameter type is wrong. A `str` is a `Sequence[str]` too: a parameter of strings refuses a bare `str` at run time or is a `tuple[str, ...]`. An `Iterable` may be a generator, which is read once.
- JSON values have one alias in the project (`type JsonValue = None | bool | int | float | str | list[JsonValue] | dict[str, JsonValue]`, or the one of pydantic; the `type` statement needs Python 3.12, before it `TypeAlias`). No `dict[str, Any]` passed through the code: parse into a model at the boundary.
- Two neighbouring fields or parameters of the same type that are easy to swap (two ids, two amounts) are keyword-only (`@dataclass(kw_only=True)`, a bare `*` in the signature): a positional swap then cannot happen. Values that must never mix get a `NewType`.
- A frozen dataclass or model holds immutable fields too (`tuple`, `frozenset`): a `dict`, a `list` or a `MappingProxyType` over a dict inside makes "frozen" untrue and `hash()` raise.
- `Callable[..., T]` switches argument checking off: write the parameters, or a `Protocol` with `__call__` when there are keywords.

## Values the checker calls unknown

- A library without types, or with partial ones (`reportUnknownMemberType`, `reportUnknownVariableType`, `reportUnknownArgumentType`): wrap it behind one typed function or class of the project and keep the single suppression there, with the rule and the reason, or give it a local stub (a `typings/` folder, `stubPath` of pyright). Do not repeat the suppression at every use.
- A lambda whose parameters the checker cannot infer (`reportUnknownLambdaType`): give it a typed target, or write a `def`.
- A row from the database: name the columns in the query and unpack by name into a typed record (the skill `python:python-db`). A parsed command line: `argparse.Namespace` is untyped, so turn it into a typed dataclass once, right after parsing.
- `x or default` treats `0`, `""` and an empty container as missing: write `default if x is None else x` where those are valid values.

## Variants

- A union or an `Enum` is dispatched with `match`, and the last case is `case _: assert_never(value)`: a new member then fails the type check instead of falling into the last branch. No chain of `isinstance` or `is not None` with a silent final `else`.
- A state is a member, not an absence: `None` that means "the third reason" or a subclass told apart by `isinstance` in several places becomes an `Enum` field. A record whose fields allow combinations that make no sense is split into variants.
- Narrow with `isinstance` or `is None`. `TypeIs` (Python 3.13, or `typing_extensions`) and `TypeGuard` are trusted by the checker like a cast: the function checks everything the type promises. `cast` only where the code has just checked what the checker cannot see, with the reason in a comment; never `cast(T, None)` and never a cast to a shape the library does not really return.
- An annotation is not wider than what the body accepts: a function that needs a `dict` does not announce `Mapping`.

## Tests

- Tests are typed like the code: a fake implements the `Protocol` of what it replaces, a helper returns typed data, and an override keeps the signature of the original (no `Any`).
- Access to a private name from a test goes through one helper with one suppression (`reportPrivateUsage`), not through a suppression in every test.
