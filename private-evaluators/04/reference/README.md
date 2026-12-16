# DispatchLedger

- `days(start, end)` lists integer days inclusively.
- `utc(text)` converts ISO-8601 timestamps with offsets into UTC, retaining ISO-8601 formatting.
- `label(customer)` returns a stripped name or unknown for missing, null or blank names.
- `select_jobs(db, state)` returns IDs from jobs(id, state) in ID order for exactly that state.
- `tags(value, selected=None)` appends to a supplied list or creates a fresh list.
- `page(items, number, size)` takes one-based pages with positive sizes.
- `read_note(path)` returns the UTF-8 text and closes the stream.
- `Stock(units).reserve()` returns a Boolean and atomically decrements available stock on success.
- `parse(text)` returns decoded JSON, or an empty dictionary for malformed input. Type errors propagate.
- `Prices.put(key, value)` replaces a price, and `get(key)` reads the most recent value.
