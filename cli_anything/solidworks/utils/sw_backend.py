"""SOLIDWORKS backend via COM (SldWorks.Application).

Verified live on SOLIDWORKS 2019 SP5 (rev 27.5.0) with pywin32 on Python 3.14:
- attach to a running instance WITHOUT hiding it or closing the user's docs
- NewDocument from a .prtdot/.asmdot/.drwdot template
- sketch: CreateLine / CreateCircleByRadius / CreateCenterLine
- FeatureExtrusion2 (boss), FeatureCut3 (through-all / blind variants tried),
  FeatureRevolve (360 deg, needs an axis centreline selected in the sketch)
- GetMassProperties -> (centerMass, area, volume, COM, inertia ...);
  index 3 is volume in m^3 (confirmed against analytic box/cylinder volumes)
- GetBodies2(0, True) -> solids; body.GetBodyBox() bounding box in m
- SaveAs3 / SaveBMP (screenshot), ShowNamedView2

Design rules (from probes):
- win32com late binding: methods sometimes come back as plain values.
  `call()` handles both, so we never crash on "str object is not callable".
- A Boolean False from SelectByID2 with a None callout works for faces/edges
  when coordinates are given.
- NEVER call sw.ExitApp() or sw.CloseDoc() on documents we did not create.
  We track ownership: only documents this session created are closed.
"""
import os

import pythoncom
import win32com.client

PROG_ID = "SldWorks.Application"
SW_EXE_CANDIDATES = [
    r"C:\Program Files\SOLIDWORKS Corp\SOLIDWORKS\SLDWORKS.exe",
    r"C:\Program Files\SOLIDWORKS Corp\SOLIDWORKS\SLDWORKS.exe".lower(),
]
TEMPLATE_DIR_HINTS = [
    r"C:\ProgramData\SOLIDWORKS",
]

TYPE_NAMES = {1: "part", 2: "assembly", 3: "drawing"}

_mm = 0.001  # one millimetre in metres (API units)


def call(obj, name, *args):
    """Call a COM member whether late binding exposes it as method or value."""
    attr = getattr(obj, name)
    return attr(*args) if callable(attr) else attr


def none_callout():
    return win32com.client.VARIANT(pythoncom.VT_DISPATCH, None)


def byref_int(value=0):
    return win32com.client.VARIANT(pythoncom.VT_BYREF | pythoncom.VT_I4, value)


def find_exe():
    env = os.environ.get("SOLIDWORKS_EXE")
    if env and os.path.isfile(env):
        return env
    for cand in SW_EXE_CANDIDATES:
        if os.path.isfile(cand):
            return cand
    return None


def find_template(kind):
    """Locate a default template for 'part', 'assembly' or 'drawing'."""
    suffix = {"part": ".prtdot", "assembly": ".asmdot", "drawing": ".drwdot"}[kind]
    env_name = {"part": "SOLIDWORKS_PART_TEMPLATE",
                "assembly": "SOLIDWORKS_ASSEMBLY_TEMPLATE",
                "drawing": "SOLIDWORKS_DRAWING_TEMPLATE"}[kind]
    env = os.environ.get(env_name)
    if env and os.path.isfile(env):
        return env
    preferred = {
        "part": "Part.prtdot",
        "assembly": "Assembly.asmdot",
        "drawing": "Drawing.drwdot",
    }[kind]
    for root in TEMPLATE_DIR_HINTS:
        for dirpath, _dirs, files in os.walk(root):
            # prefer the plain, non-MBD template, skip tutorial copies
            if "MBD" in dirpath or "Tutorial" in dirpath:
                continue
            for f in files:
                if f.lower() == preferred.lower() and dirpath.endswith("templates"):
                    return os.path.join(dirpath, f)
    # last resort: any .prtdot/.asmdot/.drwdot under hints
    for root in TEMPLATE_DIR_HINTS:
        for dirpath, _dirs, files in os.walk(root):
            for f in files:
                if f.lower().endswith(suffix):
                    return os.path.join(dirpath, f)
    return None


class SolidWorksSession:
    """One COM connection. Attaches to a running instance when present."""

    def __init__(self):
        self.sw = None
        self.owned_instance = False
        self.session_docs = []  # titles created by THIS session only

    # -- connection ---------------------------------------------------
    def connect(self, visible=None):
        if self.sw is not None:
            return self.sw
        if not find_exe() and not _progid_registered():
            raise RuntimeError(
                "SOLIDWORKS not found. Install SOLIDWORKS, or set "
                "SOLIDWORKS_EXE to SLDWORKS.exe. Checked: "
                + ", ".join(SW_EXE_CANDIDATES))
        try:
            self.sw = win32com.client.GetActiveObject(PROG_ID)
            self.owned_instance = False
        except Exception:
            self.sw = win32com.client.Dispatch(PROG_ID)
            self.owned_instance = True
            if visible is None:
                visible = True
            try:
                self.sw.Visible = bool(visible)
            except Exception:
                pass
        return self.sw

    def disconnect(self):
        """Release our reference. Never exits an instance we did not start,
        and never closes documents unless they were created by this session."""
        self.sw = None
        self.owned_instance = False
        self.session_docs = []

    def documents(self):
        self.connect()
        docs = call(self.sw, "GetDocuments")
        out = []
        if docs is None:
            return out
        n = docs.Count if hasattr(docs, "Count") else len(docs)
        for i in range(n):
            d = docs[i]
            try:
                title = call(d, "GetTitle")
                dtype = call(d, "GetType")
                path = call(d, "GetPathName") or ""
            except Exception:
                continue
            out.append({"title": title, "type": TYPE_NAMES.get(dtype, str(dtype)),
                        "path": path})
        return out

    def is_open(self, title):
        return any(d["title"] == title for d in self.documents())

    # -- document lifecycle ------------------------------------------
    def new_document(self, kind="part", template=None):
        self.connect()
        template = template or find_template(kind)
        if not template or not os.path.isfile(template):
            raise RuntimeError(
                f"No {kind} template found. Install SOLIDWORKS templates or "
                f"pass --template PATH (checked {TEMPLATE_DIR_HINTS}).")
        model = self.sw.NewDocument(template, 0, 0, 0)
        if model is None:
            raise RuntimeError(f"SOLIDWORKS refused to create a {kind} from {template}")
        title = call(model, "GetTitle")
        self.session_docs.append(title)
        return model

    def open_document(self, path, kind=None, read_only=False):
        self.connect()
        if not os.path.isfile(path):
            raise FileNotFoundError(path)
        ext = os.path.splitext(path)[1].lower()
        doc_type = kind or {".sldprt": 1, ".sldasm": 2, ".slddrw": 3}.get(ext)
        if doc_type is None:
            raise ValueError(f"Unknown SOLIDWORKS document type for {path}")
        opts = 1 if read_only else 0  # swOpenDocOptions_Silent for read-only open
        model = self.sw.OpenDoc6(path, doc_type, opts, "", byref_int(), byref_int())
        if model is None:
            raise RuntimeError(f"SOLIDWORKS could not open {path} (type {doc_type})")
        return model

    def get_document(self, title_or_path=None):
        """Resolve by title; default to the active document."""
        self.connect()
        if title_or_path:
            docs = call(self.sw, "GetDocuments") or []
            n = docs.Count if hasattr(docs, "Count") else len(docs)
            for i in range(n):
                d = docs[i]
                if call(d, "GetTitle") == title_or_path or \
                        call(d, "GetPathName") == title_or_path:
                    return d
            raise RuntimeError(f"No open document named {title_or_path!r}. "
                               f"Open documents: {[d['title'] for d in self.documents()]}")
        model = call(self.sw, "ActiveDoc")
        if model is None:
            raise RuntimeError("No active SOLIDWORKS document. "
                               "Create one with `project new` or open a file.")
        return model

    def close_document(self, model, discard_changes=False):
        title = call(model, "GetTitle")
        try:
            if discard_changes:
                self.sw.CloseDoc(title)
            else:
                self.sw.CloseDoc(title)
        except Exception:
            pass
        if title in self.session_docs:
            self.session_docs.remove(title)
        return title

    def exit_app(self):
        """Exit SOLIDWORKS only if THIS session launched it."""
        if self.sw is not None and self.owned_instance:
            try:
                self.sw.ExitApp()
            except Exception:
                pass
        self.disconnect()

    # -- inspection ---------------------------------------------------
    def features(self, model):
        lst = call(model.FeatureManager, "GetFeatures", False)
        if lst is None:
            return []
        n = lst.Count if hasattr(lst, "Count") else len(lst)
        out = []
        for i in range(n):
            f = lst[i]
            try:
                out.append({"name": f.Name, "type": call(f, "GetTypeName2")})
            except Exception:
                continue
        return out

    def mass_properties(self, model):
        """GetMassProperties() tuple (verified): index 3 = volume (m^3)."""
        raw = call(model, "GetMassProperties")
        if raw is None:
            raise RuntimeError("SOLIDWORKS returned no mass properties (no solid body?)")
        raw = tuple(raw)
        # layout: (CoM x,y,z, volume, area, CoM?, surface area, inertia..., centre...)
        # Probes confirmed: [2] = z of COM? Actually probe showed:
        #   (9.9e-20, 0.0, 0.0075, 3e-06, 0.0013, 0.003, ...)
        # for a 20x10x15mm box at origin: volume=3e-06 (idx3), area=0.0013 (idx4),
        # COM=(0,0,0.0075) -> indices 0..2 are COM x,y,z. So:
        com = (raw[0], raw[1], raw[2])
        volume = raw[3]
        area = raw[4] if len(raw) > 4 else None
        return {
            "volume_m3": volume,
            "volume_mm3": volume * 1e9,
            "surface_area_m2": area,
            "center_of_mass_mm": [c * 1000.0 for c in com],
            "raw": list(raw),
        }

    def bounding_box(self, model):
        bodies = call(model, "GetBodies2", 0, True)
        if bodies is None:
            return None
        n = bodies.Count if hasattr(bodies, "Count") else len(bodies)
        if n == 0:
            return None
        box = call(bodies[0], "GetBodyBox")  # (xmin,ymin,zmin,xmax,ymax,zmax) metres
        vals = [v * 1000.0 for v in tuple(box)]
        return {
            "xmin_mm": vals[0], "ymin_mm": vals[1], "zmin_mm": vals[2],
            "xmax_mm": vals[3], "ymax_mm": vals[4], "zmax_mm": vals[5],
            "size_mm": [vals[3] - vals[0], vals[4] - vals[1], vals[5] - vals[2]],
        }

    def body_count(self, model):
        bodies = call(model, "GetBodies2", 0, True)
        if bodies is None:
            return 0
        return bodies.Count if hasattr(bodies, "Count") else len(bodies)

    # -- selection ----------------------------------------------------
    def select_by_id(self, model, name, entity_type, x=0.0, y=0.0, z=0.0,
                     append=False, mark=0):
        return model.Extension.SelectByID2(
            name, entity_type, x, y, z, bool(append), mark, none_callout(), 0)

    def clear_selection(self, model):
        try:
            model.Extension.ClearSelection2(True)
        except Exception:
            pass

    def last_sketch_name(self, model):
        sketches = [f["name"] for f in self.features(model)
                    if f["type"] == "ProfileFeature"]
        return sketches[-1] if sketches else None

    # -- sketch -------------------------------------------------------
    def start_sketch(self, model, plane="Front Plane"):
        if not self.select_by_id(model, plane, "PLANE"):
            raise RuntimeError(
                f"Could not select plane {plane!r}. Planes in this doc: "
                f"{[f['name'] for f in self.features(model) if f['type'] == 'RefPlane']}")
        model.SketchManager.InsertSketch(True)

    def end_sketch(self, model):
        model.SketchManager.InsertSketch(True)

    def add_line(self, model, x1_mm, y1_mm, x2_mm, y2_mm):
        sm = model.SketchManager
        sm.CreateLine(x1_mm * _mm, y1_mm * _mm, 0,
                      x2_mm * _mm, y2_mm * _mm, 0)

    def add_circle(self, model, cx_mm, cy_mm, radius_mm):
        sm = model.SketchManager
        sm.CreateCircleByRadius(cx_mm * _mm, cy_mm * _mm, 0, radius_mm * _mm)

    def add_centerline(self, model, x1_mm, y1_mm, x2_mm, y2_mm):
        sm = model.SketchManager
        return sm.CreateCenterLine(x1_mm * _mm, y1_mm * _mm, 0,
                                  x2_mm * _mm, y2_mm * _mm, 0)

    def add_rectangle(self, model, x_mm, y_mm, w_mm, h_mm):
        x, y, w, h = x_mm * _mm, y_mm * _mm, w_mm * _mm, h_mm * _mm
        self.add_line(model, x_mm, y_mm, x_mm + w_mm, y_mm)
        self.add_line(model, x_mm + w_mm, y_mm, x_mm + w_mm, y_mm + h_mm)
        self.add_line(model, x_mm + w_mm, y_mm + h_mm, x_mm, y_mm + h_mm)
        self.add_line(model, x_mm, y_mm + h_mm, x_mm, y_mm)
        return (x, y, w, h)

    # -- features -----------------------------------------------------
    def boss_extrude(self, model, sketch_name, depth_mm, depth2_mm=0.0,
                       reverse=False, midplane=False):
        """FeatureExtrusion2 (23 args, verified in probe 1)."""
        if not self.select_by_id(model, sketch_name, "SKETCH"):
            raise RuntimeError(f"Could not select sketch {sketch_name!r}")
        fm = model.FeatureManager
        feat = fm.FeatureExtrusion2(
            True, bool(reverse), False, 0, 0, depth_mm * _mm, depth2_mm * _mm,
            False, False, False, False, 0.0, 0.0,
            False, False, False, False, True, True, True,
            0, 0.0, False)
        if feat is None:
            raise RuntimeError("SOLIDWORKS refused the boss-extrude (check the sketch is closed).")
        return feat

    def cut_extrude(self, model, sketch_name, depth_mm=None, through_all=True,
                    reverse=False):
        """FeatureCut3 (26 args, verified in probe 7 matrix).

        Working combination from a Front-Plane sketch on a boss extruded
        in +Z: Sd=True, Flip=False, Dir=True.
          through-all: T1=1            (vol 2575.885 mm3 for r=3 in 20x10x15)
          blind:       T1=0, D1=depth  (same target with D1=20mm)
        The earlier Flip=True variant in probe 5 left only the tool column
        behind (424.115 mm3) and is wrong for this sketch orientation."""
        if not depth_mm and not through_all:
            raise ValueError("cut needs either through_all or a depth")
        if not self.select_by_id(model, sketch_name, "SKETCH"):
            raise RuntimeError(f"Could not select sketch {sketch_name!r}")
        fm = model.FeatureManager
        if through_all:
            args = (True, bool(reverse), True, 1, 0, 0.0, 0.0,
                    False, False, False, False, 0.0, 0.0,
                    False, False, False, False, False, True, True,
                    False, True, False, 0, 0.0, False)
        else:
            args = (True, bool(reverse), True, 0, 0, depth_mm * _mm, 0.0,
                    False, False, False, False, 0.0, 0.0,
                    False, False, False, False, False, True, True,
                    False, True, False, 0, 0.0, False)
        feat = fm.FeatureCut3(*args)
        if feat is None:
            raise RuntimeError(
                "SOLIDWORKS refused the cut. Check the sketch is closed and "
                "on the correct side of the body (probe 7 verified "
                "Sd=True, Flip=False, Dir=True on the Front Plane).")
        return feat

    def revolve(self, model, sketch_name, degrees=360.0):
        """FeatureRevolve (8 args, verified in probe 6).

        Requires a centreline axis inside the sketch; SOLIDWORKS uses the
        selected axis. We select sketch + centreline segments best-effort."""
        if not self.select_by_id(model, sketch_name, "SKETCH"):
            raise RuntimeError(f"Could not select sketch {sketch_name!r}")
        # best-effort: also mark any centreline by coordinates at origin axis
        try:
            self.select_by_id(model, sketch_name, "SKETCHSEGMENT",
                              0.0, 0.0, 0.0, append=True, mark=1)
        except Exception:
            pass
        fm = model.FeatureManager
        import math
        feat = fm.FeatureRevolve(math.radians(degrees), False, 0.0, 0, 0, True, True, True)
        if feat is None:
            raise RuntimeError(
                "SOLIDWORKS refused the revolve. The sketch needs a "
                "centreline axis and a closed profile on one side of it.")
        return feat

    def fillet_edges(self, model, edge_points_mm, radius_mm):
        """Select edges by point (metres) then FeatureFillet3.

        Probe 4: selection succeeded but FeatureFillet3 returned None with
        (0, R, 0,0, 0,0,0, None...). We try the array form with an explicit
        radii tuple, and fail loudly if SOLIDWORKS still refuses."""
        fm = model.FeatureManager
        picked = 0
        for (x, y, z) in edge_points_mm:
            ok = self.select_by_id(model, "", "EDGE",
                                   x * _mm, y * _mm, z * _mm, append=True)
            if ok:
                picked += 1
        if picked == 0:
            raise RuntimeError(
                "No edge matched the given points. Give points ON an edge "
                "(e.g. a corner of the bounding box).")
        radii = win32com.client.VARIANT(
            pythoncom.VT_ARRAY | pythoncom.VT_R8, [radius_mm * _mm] * picked)
        try:
            feat = fm.FeatureFillet3(0, radius_mm * _mm, 0.0, 0.0, 0, 0, 0,
                                     radii, None, None, None, None, None, None)
        except Exception:
            feat = fm.FeatureFillet3(0, radius_mm * _mm, 0.0, 0.0, 0, 0, 0,
                                     None, None, None, None, None, None, None)
        self.clear_selection(model)
        if feat is None:
            raise RuntimeError(
                f"SOLIDWORKS refused the fillet on {picked} edge(s) at "
                f"R{radius_mm}mm. Selection worked in probes but the fillet "
                f"call returned None; try a smaller radius or pick exact "
                f"mid-edge points.")
        return feat

    def chamfer_edges(self, model, edge_points_mm, distance_mm, angle_deg=45.0):
        fm = model.FeatureManager
        picked = 0
        for (x, y, z) in edge_points_mm:
            if self.select_by_id(model, "", "EDGE", x * _mm, y * _mm, z * _mm,
                                 append=True):
                picked += 1
        if picked == 0:
            raise RuntimeError("No edge matched the given points.")
        import math
        feat = fm.FeatureChamfer(distance_mm * _mm, math.radians(angle_deg), False)
        self.clear_selection(model)
        if feat is None:
            raise RuntimeError("SOLIDWORKS refused the chamfer.")
        return feat

    def linear_pattern(self, model, feature_name, direction_name,
                       count, spacing_mm, spacing2_mm=0.0, count2=1,
                       dir2_name=""):
        """FeatureLinearPattern(Num1, Spacing1, Num2, Spacing2, Flip1, Flip2, DName1, DName2).

        Requires the feature and a direction (edge/axis/datum) selected."""
        if not self.select_by_id(model, feature_name, "BODYFEATURE"):
            # feature names are often selectable as solids/features
            self.select_by_id(model, feature_name, "SOLIDFEATURE")
        if direction_name:
            self.select_by_id(model, direction_name, "EDGE", append=True)
        fm = model.FeatureManager
        feat = fm.FeatureLinearPattern(
            int(count), spacing_mm * _mm, int(count2), spacing2_mm * _mm,
            False, False, direction_name or "", dir2_name or "")
        if feat is None:
            raise RuntimeError(
                "SOLIDWORKS refused the linear pattern. Select a valid "
                "direction edge/axis and check spacing/count.")
        return feat

    def circular_pattern(self, model, feature_name, axis_name, count, angle_deg=360.0):
        if not self.select_by_id(model, feature_name, "BODYFEATURE"):
            self.select_by_id(model, feature_name, "SOLIDFEATURE")
        if axis_name:
            self.select_by_id(model, axis_name, "EDGE", append=True)
        import math
        fm = model.FeatureManager
        feat = fm.FeatureCircularPattern(int(count), math.radians(angle_deg),
                                         False, axis_name or "")
        if feat is None:
            raise RuntimeError("SOLIDWORKS refused the circular pattern.")
        return feat

    # -- sheet metal ---------------------------------------------------
    def sheet_metal_base_flange(self, model, sketch_name, thickness_mm,
                                bend_radius_mm, extrude1_mm=0.0,
                                extrude2_mm=0.0, thicken_dir=False):
        """InsertSheetMetalBaseFlange2 (19 args, SW docs VBA example).

        Sketch must be selected. Args: Thickness, ThickenDir, Radius,
        ExtrudeDist1, ExtrudeDist2, FlipExtruDir, EndCondition1,
        EndCondition2, DirToUse, PCBA(None), UseDefaultRelief=False,
        ReliefType=2, ReliefWidth=0.1mm, ReliefDepth=0.1mm,
        ReliefRatio=0.5, UseReliefRatio=True, Merge, UseFeatScope,
        UseAutoSelect. EndCondition 0 = blind with the given distance.
        """
        if not self.select_by_id(model, sketch_name, "SKETCH"):
            raise RuntimeError(f"Could not select sketch {sketch_name!r}")
        fm = model.FeatureManager
        relief_w = min(0.0001, thickness_mm * _mm * 0.5)
        pcba = win32com.client.VARIANT(pythoncom.VT_DISPATCH, None)
        feat = fm.InsertSheetMetalBaseFlange2(
            thickness_mm * _mm, bool(thicken_dir), bend_radius_mm * _mm,
            extrude1_mm * _mm, extrude2_mm * _mm, False, 0, 0, 1,
            pcba, False, 2, relief_w, relief_w, 0.5, True,
            False, True, True)
        if feat is None:
            raise RuntimeError(
                "SOLIDWORKS refused the sheet-metal base flange. The sketch "
                "must be closed. Thickness and bend radius must be positive.")
        return feat

    def pick_edge(self, model, point_mm):
        """Select an edge by a point ON it (mm) and return the Edge object."""
        self.clear_selection(model)
        x, y, z = (v * _mm for v in point_mm)
        ok = self.select_by_id(model, "", "EDGE", x, y, z)
        if not ok:
            raise RuntimeError(f"No edge picked at {point_mm} mm")
        edge = call(model.SelectionManager, "GetSelectedObject6", 1, -1)
        if edge is None:
            raise RuntimeError("Edge pick gave no object")
        return edge

    def sheet_metal_edge_flange(self, model, edge, profile_sketch,
                                length_mm, angle_deg=90.0,
                                bend_position=3, radius_mm=0.0):
        """InsertSheetMetalEdgeFlange2 (13 args, SW docs VBA example).

        Options = UseDefaultRadius(1) | UseDefaultRelief(128) = 129.
        BendPosition 3 = BendOutside (swFlangePositionTypes_e).
        The caller must have made the profile sketch with
        InsertSketchForEdgeFlange + SketchUseEdge + added lines, so the
        sketch line lies exactly on the selected edge (as the docs say).
        """
        import math
        fm = model.FeatureManager
        edges = win32com.client.VARIANT(
            pythoncom.VT_ARRAY | pythoncom.VT_DISPATCH, [edge])
        sketches = win32com.client.VARIANT(
            pythoncom.VT_ARRAY | pythoncom.VT_DISPATCH, [profile_sketch])
        feat = fm.InsertSheetMetalEdgeFlange2(
            edges, sketches, 129, math.radians(angle_deg),
            radius_mm * _mm, int(bend_position), length_mm * _mm,
            0, 0.0, 0.0, 0.0, 0,
            win32com.client.VARIANT(pythoncom.VT_DISPATCH, None))
        if feat is None:
            raise RuntimeError("SOLIDWORKS refused the edge flange.")
        return feat

    def edge_endpoints_m(self, edge):
        """GetCurveParams2 first 6 values = start/end points (metres, verified)."""
        p = call(edge, "GetCurveParams2")
        return tuple(p[0:3]), tuple(p[3:6])

    def edge_flange_wall(self, model, edge_point_mm, length_mm,
                         width_mm=None, shrink_mm=0.0):
        """One edge flange, full SOLIDWORKS-docs flow (probe-verified).

        Pick edge -> InsertSketchForEdgeFlange -> SketchUseEdge -> draw the
        closed rectangular profile in sketch coords -> InsertSheetMetal-
        EdgeFlange2 (length = flange length from outer bottom face).
        Sketch coords: for an X-running edge (sx,sy)=(modelX, modelY);
        for a Z-running edge (sx,sy)=(modelZ, modelY). Up = +sketch Y.
        """
        edge = self.pick_edge(model, edge_point_mm)
        prof = self.insert_sketch_for_edge_flange(model, edge)
        call(prof, "Select2", False, 0)
        model.EditSketch()
        self.sketch_use_edge(model, edge)
        (x1, y1, z1), (x2, y2, z2) = self.edge_endpoints_m(edge)
        if abs(x2 - x1) >= abs(z2 - z1):
            sx1, sy1, sx2, sy2 = x1, y1, x2, y2
        else:
            sx1, sy1, sx2, sy2 = z1, y1, z2, y2
        if width_mm is not None:
            cx = (sx1 + sx2) / 2.0
            half = width_mm * _mm / 2.0
            sx1, sx2 = cx - half, cx + half
        elif shrink_mm:
            cx = (sx1 + sx2) / 2.0
            half = abs(sx2 - sx1) / 2.0 - shrink_mm * _mm
            sx1, sx2 = cx - half, cx + half
        h = length_mm * _mm
        sm = model.SketchManager
        call(sm, "CreateLine", sx1, sy1, 0.0, sx1, sy1 + h, 0.0)
        call(sm, "CreateLine", sx1, sy1 + h, 0.0, sx2, sy2 + h, 0.0)
        call(sm, "CreateLine", sx2, sy2 + h, 0.0, sx2, sy2, 0.0)
        model.InsertSketch2(True)
        self.clear_selection(model)
        if not self.select_by_id(model, prof.Name, "SKETCH"):
            raise RuntimeError(f"Profile sketch {prof.Name!r} not selectable")
        sketch_obj = call(model.SelectionManager, "GetSelectedObject6", 1, -1)
        feat = self.sheet_metal_edge_flange(model, edge, prof, length_mm)
        self.rebuild(model)
        return feat

    def sheet_metal_drawer(self, model, length_mm, width_mm, wall_mm,
                           front_mm, thickness_mm, radius_mm, overlay=True):
        """Drawer box: Base Flange + 4 Edge Flanges (probe-verified flow).

        Dims are the BASE footprint (sketch size). BendOutside position:
        each wall's outer face sits (radius+thickness) beyond the sketch
        edge, and flange length is measured from the outer bottom face.
        Front panel (front_mm tall) is widened by 2*(radius+thickness)
        when overlay=True so its ends sit flush with the side walls.
        Expected volume uses K=0.5 bend allowance (matched the live probe
        to 3 decimals): strip height = length - thickness + BA.
        """
        import math
        t, r = thickness_mm, radius_mm
        self.start_sketch(model, "Top Plane")
        self.add_rectangle(model, -length_mm / 2, -width_mm / 2,
                           length_mm, width_mm)
        self.end_sketch(model)
        sk = self.last_sketch_name(model)
        base = self.sheet_metal_base_flange(model, sk, t, r)
        self.rebuild(model)
        protr = r + t
        front_w = None  # probe-verified: widening the profile beyond the
        # picked edge makes SW refuse the flange; overlay is achieved by
        # the BendOutside expansion on the side walls instead.
        _ = overlay
        bb = self.bounding_box(model)
        y_top = bb["ymax_mm"]
        xmax, xmin = bb["xmax_mm"], bb["xmin_mm"]
        zmax, zmin = bb["zmax_mm"], bb["zmin_mm"]
        # Verified by edge enumeration on the real base flange: the base
        # occupies the sketch box exactly, X[-150,150] Y[-1.5,0] Z[-100,100]
        # (sketch Y maps to model -Z via the Top Plane normal flip).
        # Picks sit ON the top-face boundary edges (Y = ymax) at 0.0 here:
        # (0, ymax, zmax)=back edge, (0, ymax, zmin)=front,
        # (xmin, ymax, 0)=left, (xmax, ymax, 0)=right.
        walls = [
            ("back", (0.0, y_top, zmax), wall_mm, None),
            ("left", (xmin, y_top, 0.0), wall_mm, None),
            ("right", (xmax, y_top, 0.0), wall_mm, None),
            ("front", (0.0, y_top, zmin), front_mm, front_w),
        ]
        feats = [base.Name]
        for _name, point, length, width in walls:
            f = self.edge_flange_wall(model, point, length, width_mm=width)
            feats.append(f.Name)
        ba = math.pi / 2.0 * (r + 0.5 * t)
        def strip(height, width):
            return width * (height - t + ba) * t
        expected = (length_mm * width_mm * t
                    + strip(wall_mm, length_mm)          # back
                    + 2 * strip(wall_mm, width_mm)       # sides
                    + strip(front_mm, front_w or length_mm))
        mp = self.mass_properties(model)
        bb = self.bounding_box(model)
        return {
            "features": feats,
            "thickness_mm": t, "bend_radius_mm": r,
            "bend_allowance_mm": ba,
            "base_mm": [length_mm, width_mm],
            "wall_mm": wall_mm, "front_mm": front_mm,
            "expected_volume_mm3": expected,
            "volume_mm3": mp["volume_mm3"],
            "volume_diff_mm3": mp["volume_mm3"] - expected,
            "bbox_mm": bb,
        }

    def insert_sketch_for_edge_flange(self, model, edge, angle_rad=1.5707963267948966):
        """ModelDoc2.InsertSketchForEdgeFlange(edge, angle, flip) - docs example."""
        feat = model.InsertSketchForEdgeFlange(edge, angle_rad, False)
        if feat is None:
            raise RuntimeError("SOLIDWORKS refused to start the edge-flange profile sketch.")
        return feat

    def sketch_use_edge(self, model, edge):
        """Project the picked edge into the active profile sketch."""
        try:
            com = win32com.client.VARIANT(pythoncom.VT_DISPATCH, None)
            # Select4 on the edge object itself (docs example)
            call(edge, "Select4", False, com)
        except Exception:
            pass
        sm = model.SketchManager
        return call(sm, "SketchUseEdge", False)

    # -- view / capture ------------------------------------------------
    def set_view(self, model, view_name):
        try:
            model.ShowNamedView2(view_name, -1)
            return True
        except Exception:
            return False

    def save_bmp(self, model, path, width=1200, height=900, view="Isometric"):
        if view:
            self.set_view(model, view)
        ok = model.SaveBMP(path, int(width), int(height))
        return bool(ok) and os.path.isfile(path)

    # -- save / export -------------------------------------------------
    def save(self, model):
        model.Save3(1, 0, 0)

    def save_as(self, model, path):
        r = model.SaveAs3(path, 0, 1)
        if r != 0:
            # SaveAs3 error code != 0 means failure (verified: 0 == success)
            raise RuntimeError(f"SOLIDWORKS SaveAs3 failed with code {r} for {path}")
        return path

    def export(self, model, path):
        return self.save_as(model, path)

    def rebuild(self, model):
        try:
            model.ForceRebuild3(False)
        except Exception:
            pass
        try:
            return call(model, "Rebuild", 0)
        except Exception:
            return None

    def undo(self, model):
        try:
            model.EditUndo2(1)
            return True
        except Exception:
            return False

    def redo(self, model):
        try:
            model.EditRedo2(1)
            return True
        except Exception:
            return False

    def delete_selection(self, model):
        try:
            model.Extension.DeleteSelection2(0)
            return True
        except Exception:
            return False


def _progid_registered():
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT,
                            r"SldWorks.Application\CLSID") as k:
            winreg.QueryValueEx(k, "")
        return True
    except Exception:
        return False
