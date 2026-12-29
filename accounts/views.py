from django.conf import settings
from django.http import HttpResponseForbidden
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Q
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_POST
from accounts.models import DataScope, User, Role
from accounts.forms import LoginForm, UserCreateForm, UserUpdateForm
from accounts.decorators import role_required
from auditlog.services import log_activity

QUICK_LOGIN_GROUP_ORDER = ['Quản trị', 'Kinh doanh', 'Kho vận', 'Tài chính', 'Nhân sự']

QUICK_LOGIN_PROFILES = [
    {
        'key': 'admin',
        'group': 'Quản trị',
        'username': 'quantri_ht',
        'role': Role.ADMIN,
        'title': 'Quản trị hệ thống',
        'description': 'Quản lý người dùng, quy trình phê duyệt và nhật ký hệ thống.',
        'scope_label': 'Toàn hệ thống',
        'redirect_url': 'reports:dashboard',
        'expected_scope': DataScope.ALL,
        'expected_branch_code': None,
    },
    {
        'key': 'ql',
        'group': 'Quản trị',
        'username': 'giamdoc',
        'role': Role.QL,
        'title': 'Quản lý doanh nghiệp',
        'description': 'Dashboard điều hành, phê duyệt nghiệp vụ và phân tích DSS.',
        'scope_label': 'Toàn hệ thống',
        'redirect_url': 'reports:dashboard',
        'expected_scope': DataScope.ALL,
        'expected_branch_code': 'CN-HN',
    },
    {
        'key': 'branch_manager',
        'group': 'Quản trị',
        'username': 'ql_hcm',
        'role': Role.QL,
        'title': 'Quản lý chi nhánh',
        'description': 'Điều hành bán hàng, tồn kho và nhân sự tại chi nhánh phụ trách.',
        'scope_label': 'Chi nhánh TP.HCM',
        'redirect_url': 'reports:dashboard',
        'expected_scope': DataScope.BRANCH,
        'expected_branch_code': 'CN-HCM',
    },
    {
        'key': 'sales',
        'group': 'Kinh doanh',
        'username': 'bh_hn',
        'role': Role.BH,
        'title': 'Nhân viên bán hàng',
        'description': 'Khách hàng, CRM, đơn bán hàng, Serial/IMEI và bảo hành.',
        'scope_label': 'Chi nhánh Hà Nội',
        'redirect_url': 'sales:order_list',
        'expected_scope': DataScope.PERSONAL,
        'expected_branch_code': 'CN-HN',
    },
    {
        'key': 'warehouse',
        'group': 'Kho vận',
        'username': 'kho_hn',
        'role': Role.KHO,
        'title': 'Nhân viên kho',
        'description': 'Nhập kho, quản lý tồn kho, kiểm kê và đề nghị nhập hàng.',
        'scope_label': 'Chi nhánh Hà Nội',
        'redirect_url': 'inventory:inventory_summary',
        'expected_scope': DataScope.BRANCH,
        'expected_branch_code': 'CN-HN',
    },
    {
        'key': 'accountant',
        'group': 'Tài chính',
        'username': 'ketoan_th',
        'role': Role.KT,
        'title': 'Kế toán',
        'description': 'Sổ quỹ thu chi, công nợ nhà cung cấp, đối soát và chi lương.',
        'scope_label': 'Toàn hệ thống',
        'redirect_url': 'finance:cash_ledger_list',
        'expected_scope': DataScope.ALL,
        'expected_branch_code': 'CN-HN',
    },
    {
        'key': 'hr',
        'group': 'Nhân sự',
        'username': 'nhansu',
        'role': Role.HR,
        'title': 'Nhân sự',
        'description': 'Hồ sơ nhân viên, hợp đồng, chấm công, nghỉ phép và tính lương.',
        'scope_label': 'Toàn hệ thống',
        'redirect_url': 'hr:employee_list',
        'expected_scope': DataScope.ALL,
        'expected_branch_code': 'CN-HN',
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


def _is_profile_user_valid(user, profile):
    if not user or not user.is_active:
        return False
    if user.role != profile['role']:
        return False
    if profile.get('expected_scope') and user.data_scope != profile['expected_scope']:
        return False
    expected_branch = profile.get('expected_branch_code')
    if expected_branch and (not user.branch or user.branch.code != expected_branch):
        return False
    return True


def get_quick_login_context():
    """Returns synchronized Quick Login state and grouped role cards (no usernames/passwords)."""
    is_prod = (
        getattr(settings, 'IS_PRODUCTION', True)
        or getattr(settings, 'APP_ENV', '').strip().lower() in {'production', 'prod'}
    )
    if is_prod:
        return {
            'is_production': True,
            'quick_login_enabled': False,
            'quick_login_cards': [],
            'quick_login_groups': [],
        }
    enabled = is_quick_login_allowed()
    cards = _get_quick_login_cards() if enabled else []
    groups = []
    if cards:
        grouped = {g: [] for g in QUICK_LOGIN_GROUP_ORDER}
        for c in cards:
            grouped.setdefault(c['group'], []).append(c)
        groups = [{'name': g, 'cards': grouped[g]} for g in QUICK_LOGIN_GROUP_ORDER if grouped.get(g)]
    return {
        'is_production': False,
        'quick_login_enabled': enabled and bool(cards),
        'quick_login_cards': cards,
        'quick_login_groups': groups,
    }


def _get_quick_login_cards():
    cards = []
    for profile in QUICK_LOGIN_PROFILES:
        user = User.objects.select_related('branch').filter(
            username=profile['username'],
            role=profile['role'],
            is_active=True,
        ).first()
        if not _is_profile_user_valid(user, profile):
            continue
        cards.append({
            'key': profile['key'],
            'group': profile['group'],
            'title': profile['title'],
            'description': profile['description'],
            'scope_label': profile['scope_label'],
        })
    return cards


@ensure_csrf_cookie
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
    """Passwordless staging quick-login strictly gated by server-side flags & role/branch/scope checks."""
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
        messages.error(request, "Vai trò truy cập thử nghiệm không hợp lệ.")
        return redirect('accounts:login')

    user = User.objects.select_related('branch').filter(
        username=profile['username'],
        role=profile['role'],
        is_active=True,
    ).first()
    if not _is_profile_user_valid(user, profile):
        messages.error(request, "Tài khoản vai trò này hiện không khả dụng hoặc chưa đáp ứng điều kiện truy cập.")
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
            'branch': user.branch.code if user.branch else '',
        },
        request=request,
    )
    messages.success(request, f"Đã đăng nhập với vai trò {profile['title']} ({user.get_full_name() or user.username}).")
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

