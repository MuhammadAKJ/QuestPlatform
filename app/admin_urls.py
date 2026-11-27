from django.urls import path

from app.views import admin

urlpatterns = [
    path('', admin.dashboard, name='dashboard'),
    path('codes', admin.codes, name='codes'),
    path('codes/export/<str:format_type>', admin.export_codes, name='export_codes'),
    path('reviews', admin.reviews, name='reviews'),
    path('reviews/<int:submission_id>/approve', admin.approve_submission, name='approve_submission'),
    path('reviews/<int:submission_id>/reject', admin.reject_submission, name='reject_submission'),
    path('tasks', admin.tasks, name='tasks'),
    path('tasks/<int:task_id>/toggle', admin.toggle_task, name='toggle_task'),
    path('tasks/<int:task_id>/delete', admin.delete_task, name='delete_task'),
    path('withdrawals', admin.withdrawals, name='withdrawals'),
    path('withdrawals/<int:withdrawal_id>/pay', admin.pay_withdrawal, name='pay_withdrawal'),
    path('withdrawals/<int:withdrawal_id>/reject', admin.reject_withdrawal, name='reject_withdrawal'),
    path('withdrawals/export/csv', admin.export_withdrawals_csv, name='export_withdrawals_csv'),
    path('users', admin.users, name='users'),
    path('users/<int:user_id>/toggle-status', admin.toggle_user_status, name='toggle_user_status'),
    path('settings', admin.settings_view, name='settings'),
]
