from typing import Annotated

from fastapi import APIRouter, Form, Request
from fastapi.responses import HTMLResponse
from pydantic import ValidationError

from app.dependencies.auth import CurrentUserDep
from app.dependencies.database import SessionDep
from app.routers.helpers import (
    FAMILY_MESSAGES,
    form_errors,
    home_context,
    is_htmx,
    member_list_context,
    member_page_context,
    redirect,
    render,
)
from app.schema.family import FamilyCreate
from app.services.families import (
    FamilyNameTaken,
    create_family,
    delete_family,
    get_families_with_counts,
    get_family,
    get_member,
    get_members,
)
from app.services.invitations import create_invitation, invitation_link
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


@router.get("/create_family", response_class=HTMLResponse)
def show_create_family(request: Request, session: SessionDep, user: CurrentUserDep):
    return render(
        request,
        "families/_family_create.html",
        {"new_family": False},
        page="lists/index.html",
        page_context=lambda: home_context(session, user),
    )


@router.post("/create_family", response_class=HTMLResponse)
def add_family(request: Request, session: SessionDep, user: CurrentUserDep, name: Annotated[str, Form()] = ""):
    error = None
    try:
        family = create_family(session, user, FamilyCreate(name=name))
    except ValidationError as exc:
        error = form_errors(exc, FAMILY_MESSAGES)["name"]
    except FamilyNameTaken:
        session.rollback()
        error = "You've already created a family with that name."

    if error:
        # Not name and error: the lists form on the full page uses those
        context = {"new_family": False, "family_name": name, "family_error": error}
        return render(
            request,
            "families/_family_create.html",
            context,
            page="lists/index.html",
            page_context=lambda: home_context(session, user),
            status_code=400,
        )
    session.commit()

    if is_htmx(request):
        return render(
            request,
            "families/_family_create.html",
            {"new_family": family},
            page="lists/index.html",
            page_context=lambda: home_context(session, user),
        )
    return redirect(f"/families/{family.id}")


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


@router.post("/families/{family_id}/delete", response_class=HTMLResponse)
def remove_family(request: Request, session: SessionDep, user: CurrentUserDep, family_id: int):
    name = delete_family(session, user, family_id)  # raises FamilyNotFound, handled in app.exception_handlers
    session.commit()

    if is_htmx(request):
        context = {"user": user, "families": get_families_with_counts(session, user), "deleted_family": name}
        return render(
            request,
            "families/_family_list.html",
            context,
            page="lists/index.html",
            page_context=lambda: home_context(session, user),
        )
    return redirect("/")


@router.post("/families/{family_id}/invitations", response_class=HTMLResponse)
def add_invitation(request: Request, session: SessionDep, user: CurrentUserDep, family_id: int):
    # raises FamilyNotFound, handled in app.exception_handlers
    family, raw_token = create_invitation(session, user, family_id)
    session.commit()

    # No redirect without JavaScript: the link can only be shown now, as just its hash is stored
    return render(
        request,
        "families/_family_create.html",
        {"new_family": family, "invitation_url": invitation_link(raw_token)},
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
