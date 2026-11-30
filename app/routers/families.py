from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse

from app.dependencies.auth import CurrentUserDep
from app.dependencies.database import SessionDep
from app.routers.helpers import home_context, render
from app.services.families import get_family, get_member, get_members
from app.services.present_lists import get_list, get_lists_with_counts

router = APIRouter()


@router.get("/families", response_class=HTMLResponse)
def show_families(request: Request, session: SessionDep, user: CurrentUserDep):
    context = home_context(session, user) | {"focus_families": True}
    return render(request, "families/_family_list.html", context, page="lists/index.html")


@router.get("/families/{family_id}", response_class=HTMLResponse)
def show_family(request: Request, session: SessionDep, user: CurrentUserDep, family_id: int):
    family = get_family(session, user, family_id)  # raises FamilyNotFound, handled in app.exception_handlers
    context = home_context(session, user) | {"open_family": family, "members": get_members(session, family)}
    return render(request, "families/_family_members.html", context, page="lists/index.html")


@router.get("/families/{family_id}/members/{member_id}", response_class=HTMLResponse)
def show_member(request: Request, session: SessionDep, user: CurrentUserDep, family_id: int, member_id: int):
    family = get_family(session, user, family_id)
    member = get_member(session, family, member_id)  # raises MemberNotFound, handled in app.exception_handlers
    context = home_context(session, user) | {
        "open_family": family,
        "member": member,
        "member_lists": get_lists_with_counts(session, member),  # lists is the viewer's own
    }
    return render(request, "families/_member_lists.html", context, page="lists/index.html")


@router.get("/families/{family_id}/members/{member_id}/lists/{list_id}", response_class=HTMLResponse)
def show_member_list(
    request: Request, session: SessionDep, user: CurrentUserDep, family_id: int, member_id: int, list_id: int
):
    family = get_family(session, user, family_id)
    member = get_member(session, family, member_id)
    context = home_context(session, user) | {
        "open_family": family,
        "member": member,
        "member_lists": get_lists_with_counts(session, member),
        "open_member_list": get_list(session, member, list_id),  # raises ListNotFound if it isn't the member's
    }
    return render(request, "families/_member_list_presents.html", context, page="lists/index.html")
