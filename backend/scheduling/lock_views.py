from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

from core.permissions import IsAdmin
from groups.models import StudyGroup
from scheduling.locks import parse_clock
from scheduling.models import ScheduleLock, Session


@api_view(["GET", "POST"])
@permission_classes([IsAdmin])
def admin_schedule_locks(request):
    if request.method == "GET":
        rows = []
        for lock in ScheduleLock.objects.prefetch_related("groups"):
            rows.append(
                {
                    "id": lock.id,
                    "groups": list(lock.groups.values_list("id", flat=True)),
                    "weekdays": lock.weekdays,
                    "start_time": lock.start_time.isoformat(),
                    "end_time": lock.end_time.isoformat(),
                    "starts_on": lock.starts_on.isoformat() if lock.starts_on else None,
                    "ends_on": lock.ends_on.isoformat() if lock.ends_on else None,
                }
            )
        return Response({"locks": rows})

    weekdays = request.data.get("weekdays") or []
    if not weekdays:
        return Response({"detail": "اختر يومًا واحدًا على الأقل"}, status=400)
    try:
        start = parse_clock(request.data.get("start_time"))
        end = parse_clock(request.data.get("end_time"))
    except ValueError:
        return Response({"detail": "الوقت غير صالح"}, status=400)
    if end <= start:
        return Response({"detail": "وقت النهاية بعد البداية"}, status=400)
    lock = ScheduleLock.objects.create(
        weekdays=[int(x) for x in weekdays],
        start_time=start,
        end_time=end,
        starts_on=request.data.get("starts_on") or None,
        ends_on=request.data.get("ends_on") or None,
        except_from=request.data.get("except_from") or None,
        except_to=request.data.get("except_to") or None,
    )
    group_ids = request.data.get("groups") or []
    if group_ids:
        lock.groups.set(StudyGroup.objects.filter(id__in=group_ids))
    overlapping = Session.objects.filter(start_time__isnull=False).count()
    return Response(
        {
            "id": lock.id,
            "sessions_in_range": overlapping,
            "note": "القفل لا يحذف الحصص الموجودة. انقلها بنفسك.",
        },
        status=201,
    )
