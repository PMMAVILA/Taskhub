from django.contrib.auth.decorators import login_required
from django.shortcuts import render

from . import services


@login_required
def rewards(request):
    context = {
        "points": services.points_summary(request.user),
        "streak": services.current_streak(request.user),
        "badges": services.badges_for(request.user),
        "leaderboard": services.leaderboard(request.user.profile.visible_users()),
    }
    return render(request, "rewards/rewards.html", context)
