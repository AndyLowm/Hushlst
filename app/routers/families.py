from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse

from app.dependencies.auth import CurrentUserDep
from app.dependencies.database import SessionDep
from app.routers.helpers import home_context, member_list_context, member_page_context, render
from app.services.families import get_families_with_counts, get_family, get_member, get_members
from app.services.present_lists import get_lists_with_counts

router = APIRouter()


@router.get("/families", response_class=HTMLResponse)
def show_families(request: Request, session: SessionDep, user: CurrentUserDep):
    context = {"user": user, "families": get_families_with_counts(session, user), "focus_families": True}
    return render(
        request,
        "families/_family_list.html",
        context,
        page="lists/index.html",
        page_context=lambda: home_context(session, user),
    )


@router.get("/families/{family_id}", response_class=HTMLResponse)
def show_family(request: Request, session: SessionDep, user: CurrentUserDep, family_id: int):
    family = get_family(session, user, family_id)  # raises FamilyNotFound, handled in app.exception_handlers
    context = {"user": user, "open_family": family, "members": get_members(session, family)}
    return render(
        request,
        "families/_family_members.html",
        context,
        page="lists/index.html",
        page_context=lambda: home_context(session, user),
    )


@router.get("/families/{family_id}/members/{member_id}", response_class=HTMLResponse)
def show_member(request: Request, session: SessionDep, user: CurrentUserDep, family_id: int, member_id: int):
    family = get_family(session, user, family_id)
    member = get_member(session, user, family, member_id)  # raises MemberNotFound, handled in app.exception_handlers
    context = {
        "user": user,
        "open_family": family,
        "member": member,
        "member_lists": get_lists_with_counts(session, member),  # lists is the viewer's own
    }
    return render(
        request,
        "families/_member_lists.html",
        context,
        page="lists/index.html",
        page_context=lambda: home_context(session, user),
    )


@router.get("/families/{family_id}/members/{member_id}/lists/{list_id}", response_class=HTMLResponse)
def show_member_list(
    request: Request, session: SessionDep, user: CurrentUserDep, family_id: int, member_id: int, list_id: int
):
    context = member_list_context(session, user, family_id, member_id, list_id)
    return render(
        request,
        "families/_member_list_presents.html",
        context,
        page="lists/index.html",
        page_context=lambda: member_page_context(session, user, context["member"]),
    )
