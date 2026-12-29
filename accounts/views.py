from django.conf import settings
from django.http import HttpResponseForbidden
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Q
from django.views.decorators.http import require_POST
from accounts.models import DataScope, User, Role
from accounts.forms import LoginForm, UserCreateForm, UserUpdateForm
from accounts.decorators import role_required
from auditlog.services import log_activity

QUICK_LOGIN_PROFILES = [
    {
        'key': 'admin',
        'username': 'quantri_ht',
        'role': Role.ADMIN,
        'title': 'Quản trị hệ thống',
        'description': 'Quản lý tài khoản, quy trình phê duyệt và nhật ký hệ thống (không xem bảng lương).',
        'scope_label': 'Toàn hệ thống',
        'icon': 'bi-shield-lock-fill',
        'accent': '#dc2626',
        'bg': '#fef2f2',
        'redirect_url': 'reports:dashboard',
        'expected_scope': DataScope.ALL,
    },
    {
        'key': 'ql',
        'username': 'giamdoc',
        'role': Role.QL,
        'title': 'Quản lý doanh nghiệp',
        'description': 'Dashboard điều hành, duyệt đề nghị/lương, DSS dự báo và báo cáo toàn công ty.',
        'scope_label': 'Toàn hệ thống',
        'icon': 'bi-graph-up-arrow',
        'accent': '#7c3aed',
        'bg': '#f5f3ff',
        'redirect_url': 'reports:dashboard',
        'expected_scope': DataScope.ALL,
    },
    {
        'key': 'branch_manager',
        'username': 'ql_hcm',
        'role': Role.QL,
        'title': 'Quản lý chi nhánh',
        'description': 'Điều hành bán hàng, tồn kho, nhân sự và CRM trong phạm vi chi nhánh được giao.',
        'scope_label': 'Chi nhánh TP.HCM',
        'icon': 'bi-building-check',
        'accent': '#2563eb',
        'bg': '#eff6ff',
        'redirect_url': 'reports:dashboard',
        'expected_scope': DataScope.BRANCH,
    },
    {
        'key': 'sales',
        'username': 'bh_hn',
        'role': Role.BH,
        'title': 'Nhân viên bán hàng',
        'description': 'Quản lý khách hàng, CRM, lập đơn bán hàng, Serial/IMEI và tiếp nhận bảo hành.',
        'scope_label': 'Chi nhánh Hà Nội · Cá nhân',
        'icon': 'bi-cart-check-fill',
        'accent': '#059669',
        'bg': '#ecfdf5',
        'redirect_url': 'sales:order_list',
        'expected_scope': DataScope.PERSONAL,
    },
    {
        'key': 'warehouse',
        'username': 'kho_hn',
        'role': Role.KHO,
        'title': 'Nhân viên kho',
        'description': 'Nhập kho, quản lý tồn kho, kiểm kê điều chỉnh và lập đề nghị nhập hàng SCM.',
        'scope_label': 'Chi nhánh Hà Nội',
        'icon': 'bi-box-seam-fill',
        'accent': '#d97706',
        'bg': '#fffbeb',
        'redirect_url': 'inventory:inventory_summary',
        'expected_scope': DataScope.BRANCH,
    },
    {
        'key': 'accountant',
        'username': 'ketoan_th',
        'role': Role.KT,
        'title': 'Kế toán',
        'description': 'Sổ quỹ thu - chi, công nợ NCC, đối soát tài chính, duyệt bước 1 và chi trả lương.',
        'scope_label': 'Toàn hệ thống',
        'icon': 'bi-cash-coin',
        'accent': '#0891b2',
        'bg': '#ecfeff',
        'redirect_url': 'finance:cash_ledger_list',
        'expected_scope': DataScope.ALL,
    },
    {
        'key': 'hr',
        'username': 'nhansu',
        'role': Role.HR,
        'title': 'Nhân sự',
        'description': 'Hồ sơ nhân viên, hợp đồng lao động, chấm công thủ công, nghỉ phép và bảng lương.',
        'scope_label': 'Toàn hệ thống',
        'icon': 'bi-people-fill',
        'accent': '#db2777',
        'bg': '#fdf2f8',
        'redirect_url': 'hr:employee_list',
        'expected_scope': DataScope.ALL,
    },
]
QUICK_LOGIN_PROFILE_MAP = {p['key']: p for p in QUICK_LOGIN_PROFILES}


def is_quick_login_allowed():
    """
    Single authoritative check for Quick Login availability.
    Strictly enabled ONLY on explicitly configured non-production staging/dev environments.
    Defaults to False if anything is ambiguous.
    """
    if getattr(settings, 'IS_PRODUCTION', True):
        return False
    app_env = getattr(settings, 'APP_ENV', '').strip().lower()
    if app_env in {'production', 'prod'}:
        return False
    if not getattr(settings, 'DEMO_QUICK_LOGIN_ENABLED', False):
        return False
    db_name = str(settings.DATABASES.get('default', {}).get('NAME', '')).lower()
    return app_env in {'staging', 'dev', 'local'} or ('staging' in db_name)


def get_quick_login_context():
    """Returns synchronized Quick Login state and eligible role cards for login_view."""
    is_prod = (
        getattr(settings, 'IS_PRODUCTION', True)
        or getattr(settings, 'APP_ENV', '').strip().lower() in {'production', 'prod'}
    )
    if is_prod:
        return {
            'is_production': True,
            'quick_login_enabled': False,
            'quick_login_cards': [],
        }
    enabled = is_quick_login_allowed()
    cards = _get_quick_login_cards() if enabled else []
    return {
        'is_production': False,
        'quick_login_enabled': enabled and bool(cards),
        'quick_login_cards': cards,
    }


def _get_quick_login_cards():
    cards = []
    for profile in QUICK_LOGIN_PROFILES:
        user = User.objects.filter(
            username=profile['username'],
            role=profile['role'],
            is_active=True,
        ).first()
        if not user:
            continue
        if profile.get('expected_scope') and user.data_scope != profile['expected_scope']:
            continue
        cards.append({
            'key': profile['key'],
            'title': profile['title'],
            'description': profile['description'],
            'scope_label': profile['scope_label'],
            'icon': profile['icon'],
            'accent': profile['accent'],
            'bg': profile['bg'],
        })
    return cards


def login_view(request):
    if request.user.is_authenticated:
        return redirect('reports:dashboard')

    if request.method == 'POST':
        form = LoginForm(request.POST)
        if form.is_valid():
            user = form.user
            login(request, user)
            log_activity(
                user=user,
                action='LOGIN',
                obj=user,
                changes={'status': 'Đăng nhập thành công', 'mode': 'password'},
                request=request
            )
            messages.success(request, f"Chào mừng {user.get_full_name() or user.username} ({user.get_role_display()}) đăng nhập thành công!")
            next_url = request.GET.get('next') or request.POST.get('next')
            if next_url:
                return redirect(next_url)
            return redirect('reports:dashboard')
    else:
        form = LoginForm()

    ql_ctx = get_quick_login_context()

    return render(request, 'accounts/login.html', {
        'form': form,
        **ql_ctx,
    })


@require_POST
def quick_login_view(request):
    """Passwordless staging quick-login strictly gated by server-side flags & role checks."""
    if not is_quick_login_allowed():
        log_activity(
            user=None,
            action='LOGIN',
            changes={
                'object_repr': 'Quick Login Denied',
                'status': 'Bị từ chối vì quick login đang tắt hoặc chạy production',
                'mode': 'quick_login',
            },
            request=request,
        )
        return HttpResponseForbidden("Chức năng đăng nhập nhanh hiện đang bị tắt.")

    profile_key = request.POST.get('profile', '').strip()
    profile = QUICK_LOGIN_PROFILE_MAP.get(profile_key)
    if not profile:
        messages.error(request, "Vai trò truy cập nhanh không hợp lệ.")
        return redirect('accounts:login')

    user = User.objects.filter(
        username=profile['username'],
        role=profile['role'],
        is_active=True,
    ).first()
    if not user or (profile.get('expected_scope') and user.data_scope != profile['expected_scope']):
        messages.error(request, "Tài khoản vai trò này hiện không khả dụng hoặc đã bị khóa.")
        return redirect('accounts:login')

    login(request, user, backend='django.contrib.auth.backends.ModelBackend')
    log_activity(
        user=user,
        action='LOGIN',
        obj=user,
        changes={
            'status': 'Đăng nhập nhanh thành công',
            'mode': 'quick_login',
            'profile': profile_key,
            'role': user.role,
        },
        request=request,
    )
    messages.success(request, f"Đã truy cập nhanh với vai trò {profile['title']} ({user.get_full_name() or user.username}).")
    return redirect(profile['redirect_url'])

def logout_view(request):
    if request.user.is_authenticated:
        user = request.user
        log_activity(
            user=user,
            action='LOGOUT',
            obj=user,
            changes={'status': 'Đăng xuất'},
            request=request
        )
        logout(request)
        messages.info(request, "Bạn đã đăng xuất khỏi hệ thống.")
    return redirect('accounts:login')

@login_required
def profile_view(request):
    user = request.user
    if request.method == 'POST':
        first_name = request.POST.get('first_name', '').strip()
        last_name = request.POST.get('last_name', '').strip()
        email = request.POST.get('email', '').strip()
        phone = request.POST.get('phone', '').strip()

        user.first_name = first_name
        user.last_name = last_name
        user.email = email
        user.phone = phone
        user.save()
        messages.success(request, "Cập nhật thông tin cá nhân thành công!")
        return redirect('accounts:profile')

    return render(request, 'accounts/profile.html', {'user_obj': user})

@login_required
@role_required([Role.ADMIN])
def user_list_view(request):
    query = request.GET.get('q', '').strip()
    role_filter = request.GET.get('role', '')
    users = User.objects.all().order_by('-date_joined')

    if query:
        users = users.filter(
            Q(username__icontains=query) |
            Q(first_name__icontains=query) |
            Q(last_name__icontains=query) |
            Q(email__icontains=query) |
            Q(phone__icontains=query)
        )
    if role_filter:
        users = users.filter(role=role_filter)

    paginator = Paginator(users, 15)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)

    return render(request, 'accounts/user_list.html', {
        'page_obj': page_obj,
        'query': query,
        'role_filter': role_filter,
        'roles': Role.choices,
    })

@login_required
@role_required([Role.ADMIN])
def user_create_view(request):
    if request.method == 'POST':
        form = UserCreateForm(request.POST)
        if form.is_valid():
            new_user = form.save()
            log_activity(
                user=request.user,
                action='CREATE',
                obj=new_user,
                changes={'username': new_user.username, 'role': new_user.role},
                request=request
            )
            messages.success(request, f"Đã tạo tài khoản {new_user.username} thành công!")
            return redirect('accounts:user_list')
    else:
        form = UserCreateForm()

    return render(request, 'accounts/user_form.html', {'form': form, 'title': 'Thêm mới tài khoản'})

@login_required
@role_required([Role.ADMIN])
def user_edit_view(request, pk):
    user_obj = get_object_or_404(User, pk=pk)
    if request.method == 'POST':
        form = UserUpdateForm(request.POST, instance=user_obj)
        if form.is_valid():
            updated_user = form.save()
            log_activity(
                user=request.user,
                action='UPDATE',
                obj=updated_user,
                changes={'username': updated_user.username, 'role': updated_user.role, 'is_active': updated_user.is_active},
                request=request
            )
            messages.success(request, f"Cập nhật tài khoản {updated_user.username} thành công!")
            return redirect('accounts:user_list')
    else:
        form = UserUpdateForm(instance=user_obj)

    return render(request, 'accounts/user_form.html', {'form': form, 'title': f'Sửa tài khoản {user_obj.username}'})

@login_required
@role_required([Role.ADMIN])
def user_toggle_active_view(request, pk):
    user_obj = get_object_or_404(User, pk=pk)
    if user_obj == request.user:
        messages.error(request, "Không thể tự khóa tài khoản của chính mình!")
        return redirect('accounts:user_list')

    user_obj.is_active = not user_obj.is_active
    user_obj.save()
    status_str = "Kích hoạt" if user_obj.is_active else "Khóa"
    log_activity(
        user=request.user,
        action='UPDATE',
        obj=user_obj,
        changes={'is_active': user_obj.is_active, 'status': status_str},
        request=request
    )
    messages.success(request, f"Đã {status_str} tài khoản {user_obj.username} thành công!")
    return redirect('accounts:user_list')

