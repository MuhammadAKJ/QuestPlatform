from django.urls import path

from app.views import main

urlpatterns = [
    path('', main.index, name='index'),
    path('dashboard', main.dashboard, name='dashboard'),
    path('quests', main.quests, name='quests'),
    path('quests/<int:task_id>', main.quest_detail, name='quest_detail'),
    path('referrals', main.referrals, name='referrals'),
    path('leaderboard', main.leaderboard, name='leaderboard'),
    path('wallet', main.wallet, name='wallet'),
    path('profile', main.profile, name='profile'),
    path('rules', main.rules, name='rules'),
]
