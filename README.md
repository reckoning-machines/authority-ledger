# authority-ledger

The ledger records authority.
It does not decide authority.

Applications own authority decisions.
`authority-ledger` owns authority history.

## What It Answers

- who governs
- why it governs
- since when
- what governed before
- why authority changed

## Storage

One append-only table:

- `authority_transfer`

No current pointer table.
No boundary table.
No entry table.

## API

- `transfer()`
- `current()`
- `transfers()`
- `explain()`

## Non-Goals

This package is not:

- a workflow engine
- a state machine
- a scheduler
- a policy engine

It does not approve, route, execute, retry, or recover anything.

## Rule

Call `transfer()` after your application decides authority changed.
Read from the ledger when you need authority history.
