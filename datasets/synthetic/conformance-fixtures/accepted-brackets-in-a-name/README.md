# accepted-brackets-in-a-name

ADR-0044: before the document is parsed, "the reader counts how deep `{` and `[` nest outside
strings; a string starts at a `"` and ends at the next `"` that no backslash escapes." The depth
limit is 2, so 5 levels are the most. The text nests only 2 objects. The brackets and braces in the
name (after an escaped quote, which does not end the string) and in the activity are inside strings.
