# Entities, on the board

The links lane publishes no register of its own; what it adds to the board
is the entity: the rows of every register that are one person or one body.
`pub.entities` (ruling 123) is one row per entity, and every reader (the
board, the scan, the report, the site) draws an entity from it. Nothing
here is a new link: the view is read from `pub.groups` and `pub.names`
alone.

## What an entity is

- **A group** of `pub.groups`: rows joined by confirmed links and `same`
  decisions, minus the pairs a decision takes out. `entity_id` is the group
  id, the group's smallest row key by bytes.
- **A lone row**: a row of `pub.names` in no group is a single-row entity.
  `entity_id` is the row's ref (`<register>:<key>`). A coupled donor's part
  row (ruling 73, ref `<donor ref>#<n>`) in no group is a row of its
  donation's entity, counted there, never one of its own (ruling 183).
- A group that holds no row of `pub.names` (two bodies joined by their
  official number, `official-number@1`: a company and its Gazette
  liquidation row) is an organisation, named from the bodies table.

## The columns

| Column | What it is |
| --- | --- |
| `entity_id` | The group id, or the lone row's ref. A reader opens the entity by it: its rows are `pub.groups` where `group_id = entity_id`, or the one row of `pub.names` where `ref = entity_id` |
| `kind` | `person`, `organisation` or `estate`, as `pub.names` has it: the kind of the row that gives the display name |
| `display_name` | The name the entity is shown under, chosen by the ordering below |
| `rows` | How many rows the entity holds (1 for a lone row; a coupled donation's part rows are counted in its own) |
| `registers` | The distinct registers of its rows, sorted by bytes |
| `contested` | The group is contested (the watch flagged a link in it, or a `not the same` decision contradicts it); never for a lone row |
| `politician` | Any row of the entity is a politician's (as `pub.names` marks it) |
| `built_at` | When the build made it, the groups' own build |
| `suppressed` | The display name is a suppressed or withheld one: every row of the entity carries the flag (ruling 142, 4 November 2026: the flag is carried, a product applies it at its export) |

## The display name: one ordering every reader shares

Among the entity's rows of `pub.names`, the filed name (`name_filed`, its
whitespace folded to one space and trimmed) is chosen by:

0. **a person's or body's name before an office's** (ruling 196, 3
   December 2026: "Minister of Health" joined to the minister who held it
   on the row's date never names the minister's entity), then **an
   unsuppressed name** before a suppressed one (ruling 142), then
1. **a donation as filed** before a person its name names (ruling 183), then
2. **the most words**, a person's titles ("Hon", "Rt Hon", "Dr", "Sir" and
   the like, `links.rows.MEMBER_TITLES`) and a bracketed number at the end
   not counted, then a name with none of those before one with (ruling 183), then
3. **the most characters**, then
4. **the earliest row by ref**, compared as bytes (`COLLATE "C"`, the
   lane's one order of refs, `links.ORDER`).

So "John Andrew Smith" is chosen over "John Smith", "John Smith" over "J
Smith", and of two rows filed "John Smith" the one whose ref is smallest
by bytes. This is ruling 105's decision 1 as the board's `people.fullest`
already reads it, so a reader that still has its own copy of that rule
chooses the same name; it should read this column instead and never
re-derive it. Where the group holds no row of `pub.names`, the same
ordering runs over the names of its bodies in `links.bodies`.

A suppressed name is never in `pub.names`, so it is never a display name
and never counted in `rows` (hard limit 16). No address is in the view.

## On the board

An entity appears as the results pane's entry and the dossier's heading:
`display_name`, then `rows` and the count of `registers`, with the
`contested` and `politician` marks. The graph's one state (ruling 120) is
these entities, each a node. The lane's own line on the board: the
outside check's item 11 (the entities equal the groups plus the lone
rows) and the last `qv4-links-build` run.
