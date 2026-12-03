# -*- coding: utf-8 -*-
__title__ = u"Dim Ref\nPlanes"
__doc__ = u"""Quét và chọn tất cả Reference Plane trong view hiện tại,
sau đó tạo dimension đồng loạt cho các plane song song.
- Nếu đang chọn sẵn một số Reference Plane: chỉ dim các plane đó.
- Nếu không chọn gì: lấy tất cả Reference Plane trong view.
Hoạt động trong view Plan / Elevation / Section (và cả trong Family Editor)."""
__author__ = u"pyRevit tool"

from pyrevit import revit, DB, forms
from System.Collections.Generic import List

doc = revit.doc
uidoc = revit.uidoc
view = doc.ActiveView

MM = 304.8              # 1 ft = 304.8 mm
POS_TOL = 1e-4          # dung sai gộp plane trùng vị trí (ft)
PARALLEL_TOL = 0.999    # dung sai kiểm tra song song

ALLOWED_VIEWS = (
    DB.ViewType.FloorPlan,
    DB.ViewType.CeilingPlan,
    DB.ViewType.EngineeringPlan,
    DB.ViewType.AreaPlan,
    DB.ViewType.Elevation,
    DB.ViewType.Section,
    DB.ViewType.Detail,
)

OPT_BOTH = u"Cả hai hướng (dọc + ngang)"
OPT_V = u"Chỉ plane dọc (dim theo phương ngang)"
OPT_H = u"Chỉ plane ngang (dim theo phương dọc)"


def get_ref(rp):
    try:
        return rp.GetReference()
    except Exception:
        return rp.Reference


def collect_planes():
    """Ưu tiên plane đang chọn, nếu không có thì lấy hết trong view."""
    planes = []
    for eid in uidoc.Selection.GetElementIds():
        el = doc.GetElement(eid)
        if isinstance(el, DB.ReferencePlane):
            planes.append(el)
    if planes:
        return planes
    col = DB.FilteredElementCollector(doc, view.Id).OfClass(DB.ReferencePlane)
    return list(col)


def classify(rp, right, up):
    """'V' = plane song song với trục đứng của view (dim theo phương ngang)
    'H' = plane song song với trục ngang của view (dim theo phương dọc)."""
    d = rp.Direction.Normalize()
    if abs(d.DotProduct(up)) > PARALLEL_TOL:
        return "V"
    if abs(d.DotProduct(right)) > PARALLEL_TOL:
        return "H"
    return None


def create_dim(planes, dim_axis, ext_axis, offset):
    """Tạo 1 dimension nhiều đoạn qua các plane song song."""
    items = sorted(
        [(rp.BubbleEnd.DotProduct(dim_axis), rp) for rp in planes],
        key=lambda t: t[0]
    )

    # Bỏ plane trùng vị trí (tránh dim = 0)
    uniq = []
    for pos, rp in items:
        if not uniq or abs(pos - uniq[-1][0]) > POS_TOL:
            uniq.append((pos, rp))
    if len(uniq) < 2:
        return None

    ext_vals = []
    for _, rp in uniq:
        ext_vals.append(rp.BubbleEnd.DotProduct(ext_axis))
        ext_vals.append(rp.FreeEnd.DotProduct(ext_axis))
    ext = max(ext_vals) + offset

    base = uniq[0][1].BubbleEnd

    def pt(r, e):
        return (base
                + dim_axis.Multiply(r - base.DotProduct(dim_axis))
                + ext_axis.Multiply(e - base.DotProduct(ext_axis)))

    line = DB.Line.CreateBound(pt(uniq[0][0], ext), pt(uniq[-1][0], ext))

    ref_array = DB.ReferenceArray()
    for _, rp in uniq:
        ref_array.Append(get_ref(rp))

    return doc.Create.NewDimension(view, line, ref_array)


def main():
    if view.ViewType not in ALLOWED_VIEWS:
        forms.alert(
            u"View hiện tại không hỗ trợ. Hãy mở view Plan / Elevation / Section.",
            exitscript=True
        )

    planes = collect_planes()
    if not planes:
        forms.alert(u"Không tìm thấy Reference Plane nào.", exitscript=True)

    mode = forms.CommandSwitchWindow.show(
        [OPT_BOTH, OPT_V, OPT_H],
        message=u"Chọn hướng cần dim:"
    )
    if not mode:
        return

    right = view.RightDirection.Normalize()
    up = view.UpDirection.Normalize()

    v_planes, h_planes, skipped = [], [], []
    for rp in planes:
        kind = classify(rp, right, up)
        if kind == "V":
            v_planes.append(rp)
        elif kind == "H":
            h_planes.append(rp)
        else:
            skipped.append(rp)

    # Chọn tất cả plane trong Revit để người dùng thấy
    ids = List[DB.ElementId]([rp.Id for rp in planes])
    uidoc.Selection.SetElementIds(ids)

    # Khoảng cách dim cách plane ~10mm trên giấy, nhân theo tỉ lệ view
    scale = view.Scale if hasattr(view, "Scale") and view.Scale else 100
    offset = 10.0 * scale / MM

    created = 0
    errors = []

    with revit.Transaction(u"Dim Reference Planes"):
        if mode in (OPT_BOTH, OPT_V) and len(v_planes) >= 2:
            try:
                if create_dim(v_planes, right, up, offset):
                    created += 1
            except Exception as ex:
                errors.append(u"Plane dọc: {}".format(ex))

        if mode in (OPT_BOTH, OPT_H) and len(h_planes) >= 2:
            try:
                if create_dim(h_planes, up, right, offset):
                    created += 1
            except Exception as ex:
                errors.append(u"Plane ngang: {}".format(ex))

    msg = [
        u"Reference Plane quét được: {}".format(len(planes)),
        u"  - Dọc: {}   - Ngang: {}   - Bỏ qua (xiên/không song song view): {}".format(
            len(v_planes), len(h_planes), len(skipped)),
        u"Dimension đã tạo: {}".format(created),
    ]
    if errors:
        msg.append(u"Lỗi:")
        msg.extend(errors)
    forms.alert(u"\n".join(msg), title=u"Dim Reference Planes")


main()
