"""Tests for multi-tenant isolation."""

from libs.domain.tenancy import Role, TenantContext, clear_tenant, get_tenant, set_tenant


class TestTenantContext:
    def test_has_role(self) -> None:
        ctx = TenantContext(tenant_id="t1", user_id="u1", roles=[Role.ADMIN, Role.VIEWER])
        assert ctx.has_role(Role.ADMIN)
        assert not ctx.has_role(Role.OWNER)

    def test_can_write(self) -> None:
        admin = TenantContext(tenant_id="t1", user_id="u1", roles=[Role.ADMIN])
        assert admin.can_write()

        viewer = TenantContext(tenant_id="t1", user_id="u2", roles=[Role.VIEWER])
        assert not viewer.can_write()

    def test_can_approve(self) -> None:
        reviewer = TenantContext(tenant_id="t1", user_id="u1", roles=[Role.REVIEWER])
        assert reviewer.can_approve()

        operator = TenantContext(tenant_id="t1", user_id="u2", roles=[Role.OPERATOR])
        assert not operator.can_approve()


class TestTenantContextVar:
    def test_set_and_get(self) -> None:
        set_tenant("tenant-1")
        assert get_tenant() == "tenant-1"
        clear_tenant()
        assert get_tenant() is None

    def test_default_is_none(self) -> None:
        clear_tenant()
        assert get_tenant() is None
