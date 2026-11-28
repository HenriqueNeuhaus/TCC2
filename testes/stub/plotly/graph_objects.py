import json


class Traco(dict):
    @property
    def type(self):
        return self.get("type")

    @property
    def name(self):
        return self.get("name")


class Figure:
    def __init__(self, data=None, layout=None):
        self.data = [Traco(t) for t in (data or [])]
        self.layout = layout or {}

    def update_layout(self, **kw):
        self.layout.update(kw)
        return self

    def to_json(self):
        return json.dumps({"data": [dict(t) for t in self.data], "layout": self.layout}, default=str)


def Bar(x=None, y=None, name=None, **kw):
    return {"type": "bar", "x": list(x), "y": list(y), "name": name}


def Pie(labels=None, values=None, **kw):
    return {"type": "pie", "labels": list(labels), "values": list(values)}
