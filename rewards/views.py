from django.contrib.auth.decorators import login_required
from django.shortcuts import render
from django.utils import timezone
from django.utils.formats import date_format

from . import services


@login_required
def rewards(request):
    visible = request.user.profile.visible_users()
    context = {
        "points": services.points_summary(request.user),
        "streak": services.current_streak(request.user),
        "badges": services.badges_for(request.user),
        "leaderboard": services.leaderboard(visible),
        "monthly_leaderboard": services.monthly_leaderboard(visible),
        "mvp": services.previous_month_mvp(visible),
        "heatmap": services.activity_heatmap(request.user),
        "month_label": date_format(timezone.localdate(), "F").capitalize(),
    }
    return render(request, "rewards/rewards.html", context)
