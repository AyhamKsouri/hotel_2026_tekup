"""Règles du recrutement, au même endroit pour les vues, les tests et les données de démo.

- Les professionnels (RH, réception, cuisine, ménage) créent leur compte : sans hôtel, ils cherchent un emploi.
- Le propriétaire (admin) recrute le RH de ses hôtels ; le RH recrute réception, cuisine et ménage.
- Seul un hôtel validé par le super-administrateur peut publier des offres et embaucher.
- Accepter une proposition rattache la personne à l'hôtel, crée son contrat et clôt ses autres démarches.
- Une fin de contrat la remet « en recherche d'emploi » ; ses fiches de paie restent.
"""
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from account.models import (OPERATIONS_ROLES, ROLE_ADMIN, ROLE_HR, STAFF_ROLES, Notification, active_hr,
                            hr_taken_message)

from .models import Application, Contract, Employment, JobOffer, JobProposal, StaffProfile

User = get_user_model()


def notify(users, message):
    Notification.objects.bulk_create([Notification(user=u, message=message) for u in users if u])


# ---------------------------------------------------------------- qui recrute quoi, où
def recruiter_hotels(user):
    """Hôtels validés pour lesquels cet utilisateur peut recruter."""
    from gestion_hotel.models import Hotel
    if user.role == ROLE_HR and user.hotel_id:
        return Hotel.objects.public().filter(pk=user.hotel_id)
    if user.role == ROLE_ADMIN:
        return user.managed_hotels().public()
    return Hotel.objects.none()


def recruitable_roles(user):
    """Le propriétaire recrute le RH ; le RH recrute le personnel d'exploitation. Il faut pour cela un hôtel
    validé : un RH sans emploi ou un propriétaire pas encore vérifié ne voit ni candidats ni CV."""
    if user.role not in (ROLE_HR, ROLE_ADMIN) or not recruiter_hotels(user).exists():
        return ()
    if user.role == ROLE_HR:
        return OPERATIONS_ROLES
    return STAFF_ROLES if user.is_superuser else (ROLE_HR,)


def is_recruiter(user):
    return bool(recruitable_roles(user))


def recruiters_of(hotel, role):
    """Qui reçoit les candidatures d'une offre : le RH de l'hôtel, ou le propriétaire pour une offre de RH."""
    if role == ROLE_HR:
        return [hotel.owner]
    rh = list(User.objects.filter(role=ROLE_HR, hotel=hotel, is_active=True))
    return rh or [hotel.owner]


def job_seekers():
    """Professionnels sans emploi, actifs, visibles des recruteurs."""
    return (User.objects.filter(role__in=STAFF_ROLES, hotel__isnull=True, is_active=True)
            .filter(Q(staff_profile__isnull=True) | Q(staff_profile__open_to_work=True)))


def visible_candidates(user):
    """Ceux qu'un recruteur peut consulter : les demandeurs d'emploi des métiers qu'il recrute,
    plus toute personne ayant postulé à l'une de ses offres."""
    roles = recruitable_roles(user)
    applied = Application.objects.filter(offer__hotel__in=recruiter_hotels(user)).values('candidate')
    return User.objects.filter(Q(pk__in=job_seekers().filter(role__in=roles).values('pk')) | Q(pk__in=applied))


def profile_of(user):
    profile, _ = StaffProfile.objects.get_or_create(user=user)
    return profile


# ---------------------------------------------------------------- candidature
def can_apply(user, offer):
    """(possible ?, raison) pour qu'un professionnel postule à une offre."""
    if not user.is_authenticated or user.role not in STAFF_ROLES:
        return False, 'Créez un compte professionnel pour postuler.'
    if user.hotel_id:
        return False, 'Vous travaillez déjà dans un hôtel du groupe.'
    if user.role != offer.role:
        return False, f'Cette offre s\'adresse à un profil « {offer.role_label} ».'
    if offer.status != JobOffer.OPEN or not offer.hotel.is_public:
        return False, 'Cette offre n\'est plus ouverte.'
    if offer.role == ROLE_HR and active_hr(offer.hotel_id):
        return False, 'Ce poste de RH est déjà pourvu : un seul RH par hôtel.'
    if offer.deadline and offer.deadline < timezone.localdate():
        return False, 'La date limite de candidature est passée.'
    if Application.objects.filter(offer=offer, candidate=user).exclude(status=Application.WITHDRAWN).exists():
        return False, 'Vous avez déjà postulé à cette offre.'
    return True, ''


@transaction.atomic
def apply(user, offer, cover_letter=''):
    ok, why = can_apply(user, offer)
    if not ok:
        raise ValidationError(why)
    app, created = Application.objects.get_or_create(offer=offer, candidate=user,
                                                     defaults={'cover_letter': cover_letter})
    if not created:                       # une candidature retirée peut être renvoyée
        app.status, app.cover_letter = Application.APPLIED, cover_letter
        app.save(update_fields=['status', 'cover_letter', 'updated_at'])
    notify(recruiters_of(offer.hotel, offer.role),
           f'Nouvelle candidature de {user.full_name} pour « {offer.title} » ({offer.hotel.name}).')
    return app


STATUS_MESSAGES = {
    Application.SHORTLISTED: 'Bonne nouvelle : votre candidature « {t} » chez {h} est présélectionnée.',
    Application.INTERVIEW: '{h} vous propose un entretien pour « {t} »{w}.',
    Application.REJECTED: 'Votre candidature « {t} » chez {h} n\'a pas été retenue. Merci de votre intérêt.',
}


def move_application(app, status, interview_at=None):
    if status not in Application.MOVES.get(app.status, ()):
        raise ValidationError('Étape impossible depuis l\'état actuel de la candidature.')
    app.status = status
    if status == Application.INTERVIEW:
        app.interview_at = interview_at
    app.save(update_fields=['status', 'interview_at', 'updated_at'])
    when = f' le {timezone.localtime(interview_at):%d/%m à %H:%M}' if interview_at else ''
    notify([app.candidate], STATUS_MESSAGES[status].format(t=app.offer.title, h=app.offer.hotel.name, w=when))


def withdraw(app):
    if not app.is_open:
        raise ValidationError('Cette candidature est déjà close.')
    app.status = Application.WITHDRAWN
    app.save(update_fields=['status', 'updated_at'])


# ---------------------------------------------------------------- proposition et embauche
def send_proposal(proposal):
    """Enregistre et envoie une proposition (validée par le formulaire)."""
    if proposal.candidate.hotel_id:
        raise ValidationError(f'{proposal.candidate.full_name} travaille déjà dans un hôtel.')
    other = active_hr(proposal.hotel_id) if proposal.role == ROLE_HR else None
    if other:
        raise ValidationError(hr_taken_message(proposal.hotel, other))
    if JobProposal.objects.filter(candidate=proposal.candidate, hotel=proposal.hotel,
                                  status=JobProposal.PENDING).exists():
        raise ValidationError('Une proposition de cet hôtel attend déjà la réponse de ce candidat.')
    proposal.save()
    if proposal.application_id:
        app = proposal.application
        app.status = Application.OFFER
        app.save(update_fields=['status', 'updated_at'])
    notify([proposal.candidate], f'{proposal.hotel.name} vous propose le poste « {proposal.position} » '
                                 f'({proposal.base_salary} TND brut / mois). Répondez avant le '
                                 f'{proposal.expires_on:%d/%m/%Y}.')
    return proposal


def accept(proposal):
    """Le candidat accepte : il rejoint l'hôtel avec ce poste et ce contrat."""
    if proposal.is_expired:                     # hors transaction : l'état « expirée » doit rester enregistré
        proposal.status = JobProposal.EXPIRED
        proposal.save(update_fields=['status'])
        raise ValidationError('Cette proposition a expiré.')
    return _accept(proposal)


@transaction.atomic
def _accept(proposal):
    p = JobProposal.objects.select_for_update().select_related('hotel', 'candidate').get(pk=proposal.pk)
    user = User.objects.select_for_update().get(pk=p.candidate_id)
    if p.status != JobProposal.PENDING:
        raise ValidationError('Cette proposition n\'attend plus de réponse.')
    if user.hotel_id:
        raise ValidationError('Vous travaillez déjà dans un hôtel.')
    if not p.hotel.is_public:
        raise ValidationError('Cet hôtel ne peut plus recruter pour le moment.')
    if p.role == ROLE_HR and active_hr(p.hotel_id):
        raise ValidationError('Ce poste de RH vient d\'être pourvu : un seul RH par hôtel.')

    user.role, user.hotel = p.role, p.hotel
    user.save(update_fields=['role', 'hotel'])
    Contract.objects.update_or_create(user=user, defaults={
        'position': p.position, 'contract_type': p.contract_type, 'start_date': p.start_date,
        'end_date': p.end_date, 'base_salary': p.base_salary, 'weekly_hours': p.weekly_hours})
    Employment.objects.create(user=user, hotel=p.hotel, role=p.role, position=p.position, start=p.start_date)
    p.status, p.answered_at = JobProposal.ACCEPTED, timezone.now()
    p.save(update_fields=['status', 'answered_at'])
    # ses autres démarches se ferment
    JobProposal.objects.filter(candidate=user, status=JobProposal.PENDING).update(
        status=JobProposal.DECLINED, answered_at=timezone.now())
    Application.objects.filter(candidate=user, status__in=Application.OPEN_STATES).exclude(
        pk=p.application_id).update(status=Application.WITHDRAWN)
    if p.application_id:
        Application.objects.filter(pk=p.application_id).update(status=Application.HIRED)
        offer = p.application.offer
        if offer.hired_count >= offer.positions:
            offer.status = JobOffer.FILLED
            offer.save(update_fields=['status'])
    notify([p.sent_by] if p.sent_by else recruiters_of(p.hotel, p.role),
           f'{user.full_name} a accepté le poste « {p.position} ». Il fait maintenant partie de l\'équipe.')
    if p.role == ROLE_HR:
        close_hr_post(p.hotel, keep=p)
    return user


def close_hr_post(hotel, keep=None):
    """Le poste de RH de cet hôtel est pourvu (un seul RH par hôtel) : ses annonces de RH se ferment, les
    candidatures en cours sont refusées et les autres propositions de RH annulées ; les candidats sont prévenus."""
    offers = JobOffer.objects.filter(hotel=hotel, role=ROLE_HR, status__in=(JobOffer.OPEN, JobOffer.DRAFT))
    apps = Application.objects.filter(offer__hotel=hotel, offer__role=ROLE_HR, status__in=Application.OPEN_STATES)
    proposals = JobProposal.objects.filter(hotel=hotel, role=ROLE_HR, status=JobProposal.PENDING)
    if keep is not None:
        proposals = proposals.exclude(pk=keep.pk)
        apps = apps.exclude(pk=keep.application_id)
    told = set(apps.values_list('candidate_id', flat=True)) | set(proposals.values_list('candidate_id', flat=True))
    apps.update(status=Application.REJECTED)
    proposals.update(status=JobProposal.CANCELLED, answered_at=timezone.now())
    offers.update(status=JobOffer.FILLED)
    if told:
        notify(User.objects.filter(pk__in=told),
               f'Le poste de responsable RH de {hotel.name} a été pourvu. Merci de votre intérêt.')


def decline(proposal):
    if proposal.status != JobProposal.PENDING:
        raise ValidationError('Cette proposition n\'attend plus de réponse.')
    proposal.status, proposal.answered_at = JobProposal.DECLINED, timezone.now()
    proposal.save(update_fields=['status', 'answered_at'])
    if proposal.application_id:
        Application.objects.filter(pk=proposal.application_id, status=Application.OFFER).update(
            status=Application.WITHDRAWN)
    notify([proposal.sent_by] if proposal.sent_by else recruiters_of(proposal.hotel, proposal.role),
           f'{proposal.candidate.full_name} a décliné le poste « {proposal.position} ».')


@transaction.atomic
def release(user, reason=''):
    """Fin de contrat : la personne quitte l'hôtel et redevient demandeur d'emploi (paie conservée)."""
    today = timezone.localdate()
    Employment.objects.filter(user=user, end__isnull=True).update(end=today, end_reason=reason[:200])
    Contract.objects.filter(user=user).update(end_date=today)
    hotel = user.hotel
    user.hotel = None
    user.save(update_fields=['hotel'])
    where = hotel.name if hotel else "l'hôtel"
    notify([user], f'Votre contrat chez {where} est terminé. Votre profil est de nouveau visible des recruteurs.')
