from .graph_objects import Figure


def _xy(df, x, y):
    return [v.item() if hasattr(v, "item") else v for v in df[x]], [v.item() if hasattr(v, "item") else v for v in df[y]]


def bar(df, x=None, y=None, title=None, **kw):
    xs, ys = _xy(df, x, y)
    return Figure([{"type": "bar", "x": xs, "y": ys}], {"title": title})


def line(df, x=None, y=None, title=None, **kw):
    xs, ys = _xy(df, x, y)
    return Figure([{"type": "scatter", "x": xs, "y": ys}], {"title": title})


def pie(df, names=None, values=None, title=None, **kw):
    return Figure([{"type": "pie", "labels": list(df[names]), "values": [int(v) for v in df[values]]}], {"title": title})
