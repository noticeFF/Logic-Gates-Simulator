# logic_sim.py
import itertools
import dearpygui.dearpygui as dpg

# ----------------------------
# Logic core
# ----------------------------

def b(v) -> int:
    return 1 if bool(v) else 0

GATES = {
    "AND":  (2, lambda ins: b(all(ins))),
    "OR":   (2, lambda ins: b(any(ins))),
    "XOR":  (2, lambda ins: b((ins[0] ^ ins[1]) & 1)),
    "NAND": (2, lambda ins: b(not all(ins))),
    "NOR":  (2, lambda ins: b(not any(ins))),
    "NOT":  (1, lambda ins: b(not ins[0])),
}


class Circuit:
    def __init__(self):
        self.nodes = {}              # node_id -> dict(type=..., ...)
        self.attr_to_pin = {}         # attr_id -> (node_id, "in"/"out", index)
        self.incoming = {}            # dst_attr_id -> src_attr_id
        self.links = {}               # link_id -> (src_attr, dst_attr)

    def add_input(self, node_id, name, out_attr, value_widget):
        self.nodes[node_id] = {
            "type": "input",
            "name": name,
            "out": out_attr,
            "value_widget": value_widget,
        }
        self.attr_to_pin[out_attr] = (node_id, "out", 0)

    def add_gate(self, node_id, kind, in_attrs, out_attr):
        n_in, func = GATES[kind]
        assert len(in_attrs) == n_in
        self.nodes[node_id] = {
            "type": "gate",
            "kind": kind,
            "in": list(in_attrs),
            "out": out_attr,
            "func": func,
        }
        for i, a in enumerate(in_attrs):
            self.attr_to_pin[a] = (node_id, "in", i)
        self.attr_to_pin[out_attr] = (node_id, "out", 0)

    def add_probe(self, node_id, name, in_attr, text_widget):
        self.nodes[node_id] = {
            "type": "probe",
            "name": name,
            "in": in_attr,
            "text_widget": text_widget,
        }
        self.attr_to_pin[in_attr] = (node_id, "in", 0)

    def connect(self, link_id, src_attr, dst_attr):
        # One source per input pin: replace existing
        if dst_attr in self.incoming:
            old_src = self.incoming[dst_attr]
            # remove old link object (if exists)
            for lid, (s, d) in list(self.links.items()):
                if s == old_src and d == dst_attr:
                    if dpg.does_item_exist(lid):
                        dpg.delete_item(lid)
                    self.links.pop(lid, None)
                    break
        self.incoming[dst_attr] = src_attr
        self.links[link_id] = (src_attr, dst_attr)

    def disconnect(self, link_id):
        if link_id in self.links:
            src_attr, dst_attr = self.links.pop(link_id)
            if self.incoming.get(dst_attr) == src_attr:
                self.incoming.pop(dst_attr, None)

    def _eval_attr(self, out_attr, memo, visiting):
        # out_attr must be an output attribute of some node
        if out_attr in memo:
            return memo[out_attr]
        if out_attr in visiting:
            raise RuntimeError("Cycle detected (combinational loops are not supported).")

        visiting.add(out_attr)
        node_id, pin_type, _ = self.attr_to_pin[out_attr]
        node = self.nodes[node_id]

        if node["type"] == "input":
            v = b(dpg.get_value(node["value_widget"]))
        elif node["type"] == "gate":
            ins = []
            for in_attr in node["in"]:
                if in_attr not in self.incoming:
                    ins.append(0)  # unconnected input -> 0
                    continue
                src_attr = self.incoming[in_attr]
                ins.append(self._eval_attr(src_attr, memo, visiting))
            v = node["func"](ins)
        else:
            # probe has no output
            v = 0

        memo[out_attr] = v
        visiting.remove(out_attr)
        return v

    def eval_all_probes(self):
        memo = {}
        results = []
        for node_id, node in self.nodes.items():
            if node["type"] == "probe":
                in_attr = node["in"]
                if in_attr in self.incoming:
                    src_attr = self.incoming[in_attr]
                    v = self._eval_attr(src_attr, memo, set())
                else:
                    v = 0
                results.append((node_id, node["name"], v))
        return results

    def list_inputs(self):
        items = []
        for node_id, node in self.nodes.items():
            if node["type"] == "input":
                items.append((node_id, node["name"], node["value_widget"], node["out"]))
        # stable order by name
        items.sort(key=lambda x: x[1])
        return items

    def list_probes(self):
        items = []
        for node_id, node in self.nodes.items():
            if node["type"] == "probe":
                items.append((node_id, node["name"], node["text_widget"], node["in"]))
        items.sort(key=lambda x: x[1])
        return items


# ----------------------------
# UI helpers
# ----------------------------

c = Circuit()
node_editor_tag = "node_editor"
status_tag = "status_text"
truth_window_tag = "truth_window"
truth_table_tag = "truth_table"

counters = {"IN": 0, "PROBE": 0, "GATE": 0}


def new_name(prefix):
    counters[prefix] += 1
    return f"{prefix}{counters[prefix]}"


def add_input_node():
    name = new_name("IN")
    node_id = dpg.generate_uuid()
    out_attr = dpg.generate_uuid()
    value_widget = dpg.generate_uuid()

    with dpg.node(parent=node_editor_tag, tag=node_id, label=f"Input {name}"):
        with dpg.node_attribute(attribute_type=dpg.mvNode_Attr_Output, tag=out_attr):
            dpg.add_checkbox(tag=value_widget, label="Value (0/1)", default_value=False)
            dpg.add_text(f"Name: {name}")

    c.add_input(node_id=node_id, name=name, out_attr=out_attr, value_widget=value_widget)
    dpg.set_value(status_tag, f"Added input {name}")


def add_probe_node():
    name = new_name("PROBE")
    node_id = dpg.generate_uuid()
    in_attr = dpg.generate_uuid()
    text_widget = dpg.generate_uuid()

    with dpg.node(parent=node_editor_tag, tag=node_id, label=f"Probe {name}"):
        with dpg.node_attribute(tag=in_attr):  # input pin
            dpg.add_text("In")

        # static area to show result (no pins here)
        with dpg.node_attribute(attribute_type=dpg.mvNode_Attr_Static):
            dpg.add_text("Value: ?", tag=text_widget)

    c.add_probe(node_id=node_id, name=name, in_attr=in_attr, text_widget=text_widget)
    dpg.set_value(status_tag, f"Added probe {name}")


def add_gate_node(kind):
    gate_name = f"{kind}{(counters['GATE'] + 1)}"
    counters["GATE"] += 1

    node_id = dpg.generate_uuid()
    out_attr = dpg.generate_uuid()
    n_in, _ = GATES[kind]
    in_attrs = [dpg.generate_uuid() for _ in range(n_in)]

    with dpg.node(parent=node_editor_tag, tag=node_id, label=f"{kind} ({gate_name})"):
        for i, a in enumerate(in_attrs, start=1):
            with dpg.node_attribute(tag=a):
                dpg.add_text(f"In{i}")
        with dpg.node_attribute(attribute_type=dpg.mvNode_Attr_Output, tag=out_attr):
            dpg.add_text("Out")

    c.add_gate(node_id=node_id, kind=kind, in_attrs=in_attrs, out_attr=out_attr)
    dpg.set_value(status_tag, f"Added gate {kind}")


def on_link(sender, app_data, user_data=None):
    # app_data: (src_attr, dst_attr)
    src_attr, dst_attr = app_data
    link_id = dpg.generate_uuid()
    dpg.add_node_link(src_attr, dst_attr, parent=sender, tag=link_id)
    c.connect(link_id, src_attr, dst_attr)
    dpg.set_value(status_tag, "Link created")


def on_delink(sender, app_data, user_data=None):
    # app_data: link_id
    link_id = app_data
    c.disconnect(link_id)
    dpg.set_value(status_tag, "Link deleted")


def evaluate():
    try:
        results = c.eval_all_probes()
        if not results:
            dpg.set_value(status_tag, "No probes to evaluate")
            return
        for _, name, v in results:
            # set probe text
            for pid, pname, text_widget, _ in c.list_probes():
                if pname == name:
                    dpg.set_value(text_widget, f"Value: {v}")
        dpg.set_value(status_tag, "Evaluated")
    except Exception as e:
        dpg.set_value(status_tag, f"Error: {e}")


def build_truth_table():
    inputs = c.list_inputs()
    probes = c.list_probes()

    if not inputs:
        dpg.set_value(status_tag, "No inputs for truth table")
        return
    if not probes:
        dpg.set_value(status_tag, "No probes (outputs) for truth table")
        return

    n = len(inputs)
    if n > 10:
        dpg.set_value(status_tag, f"Too many inputs ({n}). Limit is 10.")
        return

    # create / clear truth window
    if dpg.does_item_exist(truth_window_tag):
        dpg.delete_item(truth_window_tag)

    with dpg.window(tag=truth_window_tag, label="Truth table", width=900, height=500):
        dpg.add_text(f"Inputs: {', '.join([nm for _, nm, _, _ in inputs])}")
        dpg.add_text(f"Probes: {', '.join([nm for _, nm, _, _ in probes])}")

        with dpg.table(tag=truth_table_tag, header_row=True, resizable=True,
                       borders_innerH=True, borders_innerV=True, borders_outerH=True, borders_outerV=True):
            # columns
            for _, nm, _, _ in inputs:
                dpg.add_table_column(label=nm)
            for _, nm, _, _ in probes:
                dpg.add_table_column(label=nm)

            # rows
            for combo in itertools.product([0, 1], repeat=n):
                # set input values
                for (node_id, nm, widget, _), val in zip(inputs, combo):
                    dpg.set_value(widget, bool(val))
                # eval
                out_vals = []
                try:
                    memo = {}
                    for _, pname, _, pin_in_attr in probes:
                        if pin_in_attr in c.incoming:
                            src_attr = c.incoming[pin_in_attr]
                            out_vals.append(c._eval_attr(src_attr, memo, set()))
                        else:
                            out_vals.append(0)
                except Exception as e:
                    dpg.set_value(status_tag, f"Error in truth table: {e}")
                    return

                with dpg.table_row():
                    for v in combo:
                        dpg.add_text(str(v))
                    for v in out_vals:
                        dpg.add_text(str(v))

    dpg.set_value(status_tag, "Truth table generated")



# Button callbacks (Dear PyGui passes sender, app_data, user_data)

def cb_add_input(sender, app_data, user_data):
    add_input_node()

def cb_add_probe(sender, app_data, user_data):
    add_probe_node()

def cb_add_gate(sender, app_data, user_data):
    # user_data is gate kind string
    add_gate_node(user_data)

def cb_evaluate(sender, app_data, user_data):
    evaluate()

def cb_truth_table(sender, app_data, user_data):
    build_truth_table()

# ----------------------------
# App
# ----------------------------

dpg.create_context()
dpg.create_viewport(title="Logic Gates Simulator (MVP)", width=1200, height=720)
dpg.setup_dearpygui()

with dpg.window(label="Logic Simulator", width=1200, height=720):
    with dpg.group(horizontal=True):
        with dpg.child_window(width=260, height=-1):
            dpg.add_text("Add elements")
            dpg.add_button(label="Add Input", callback=cb_add_input)
            dpg.add_button(label="Add Probe (Output)", callback=cb_add_probe)
            dpg.add_separator()
            dpg.add_text("Gates")
            for kind in ["AND", "OR", "XOR", "NAND", "NOR", "NOT"]:
                dpg.add_button(label=f"Add {kind}", callback=cb_add_gate, user_data=kind)
            dpg.add_separator()
            dpg.add_button(label="Evaluate", callback=cb_evaluate)
            dpg.add_button(label="Truth table", callback=cb_truth_table)
            dpg.add_separator()
            dpg.add_text("", tag=status_tag)

        with dpg.child_window(width=-1, height=-1):
            dpg.add_text("Schematic (drag nodes, connect pins)")
            dpg.add_node_editor(tag=node_editor_tag, callback=on_link, delink_callback=on_delink, minimap=True)

dpg.show_viewport()
dpg.start_dearpygui()
dpg.destroy_context()