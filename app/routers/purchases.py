from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse
from sqlmodel import Session

from app.dependencies.auth import CurrentUserDep
from app.dependencies.database import SessionDep
from app.models import Present, User
from app.routers.helpers import is_htmx, member_list_context, member_page_context, redirect, render
from app.services.families import get_family, get_member
from app.services.presents import get_present
from app.services.purchases import AlreadyBought, mark_bought, undo_purchase

router = APIRouter(prefix="/families/{family_id}/members/{member_id}/lists/{list_id}/presents/{present_id}")


def get_member_present(
    session: Session, user: User, family_id: int, member_id: int, list_id: int, present_id: int
) -> Present:
    """A present on a family member's list. The exceptions are handled in app.exception_handlers."""
    member = get_member(session, user, get_family(session, user, family_id), member_id)
    return get_present(session, member, list_id, present_id)


@router.post("/buy", response_class=HTMLResponse)
def buy_present(
    request: Request,
    session: SessionDep,
    user: CurrentUserDep,
    family_id: int,
    member_id: int,
    list_id: int,
    present_id: int,
):
    present = get_member_present(session, user, family_id, member_id, list_id, present_id)
    try:
        mark_bought(session, user, present)
    except AlreadyBought:
        session.rollback()
        # If it was deleted instead, this raises PresentNotFound
        get_member_present(session, user, family_id, member_id, list_id, present_id)
        context = member_list_context(session, user, family_id, member_id, list_id) | {
            "changed_present_id": present_id,
            "already_bought": True,
        }
        return render(
            request,
            "families/_member_list_presents.html",
            context,
            page="lists/index.html",
            page_context=lambda: member_page_context(session, user, context["member"]),
            status_code=400,
        )
    session.commit()

    if is_htmx(request):
        context = member_list_context(session, user, family_id, member_id, list_id) | {
            "changed_present_id": present_id
        }
        return render(
            request,
            "families/_member_list_presents.html",
            context,
            page="lists/index.html",
            page_context=lambda: member_page_context(session, user, context["member"]),
        )
    return redirect(f"/families/{family_id}/members/{member_id}/lists/{list_id}")


@router.post("/undo", response_class=HTMLResponse)
def undo_bought_present(
    request: Request,
    session: SessionDep,
    user: CurrentUserDep,
    family_id: int,
    member_id: int,
    list_id: int,
    present_id: int,
):
    present = get_member_present(session, user, family_id, member_id, list_id, present_id)
    undo_purchase(session, user, present)
    session.commit()

    if is_htmx(request):
        context = member_list_context(session, user, family_id, member_id, list_id) | {
            "changed_present_id": present_id
        }
        return render(
            request,
            "families/_member_list_presents.html",
            context,
            page="lists/index.html",
            page_context=lambda: member_page_context(session, user, context["member"]),
        )
    return redirect(f"/families/{family_id}/members/{member_id}/lists/{list_id}")
