# refused-not-utf8

Rule 2 `not_json`: "The body is not UTF-8". The activity name is the single byte FF, which occurs in
no UTF-8 text. Apart from that byte the body is one JSON value. Rule 2 has no limit, count or
position. `model.json` is not a text file.
