"""Recrutement, côté candidat et côté recruteur.

Candidat (professionnel inscrit) : offres d'emploi (pages publiques), postuler, mes candidatures,
mes propositions, mon profil / CV.
Recruteur : le RH pour réception, cuisine, ménage de son hôtel ; le propriétaire pour le RH de ses hôtels.
"""
from functools import wraps

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import Count, Q
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from account.crud import bootstrapify, paginate
from account.models import ROLE_CHOICES, STAFF_ROLES
from gestion_rooms.views import name_query, safe_next

from . import recruitment as R
from .models import Application, Contract, JobOffer, JobProposal, StaffProfile
from .recruit_forms import ApplyForm, ExperienceFormSet, InterviewForm, JobOfferForm, ProposalForm, StaffProfileForm

User = get_user_model()
ROLE_LABELS = dict(ROLE_CHOICES)


def professional_required(view):
    """Tout professionnel de l'hôtellerie (avec ou sans hôtel)."""
    @wraps(view)
    @login_required
    def inner(request, *args, **kwargs):
        if request.user.role not in STAFF_ROLES:
            raise PermissionDenied
        return view(request, *args, **kwargs)
    return inner


def recruiter_required(view):
    @wraps(view)
    @login_required
    def inner(request, *args, **kwargs):
        user = request.user
        if user.role == 'rh' and not user.hotel_id:
            return redirect('dashboard')
        if not R.is_recruiter(user):
            if user.role == 'admin':             # propriétaire dont l'hôtel n'est pas encore validé
                messages.warning(request, 'Votre hôtel doit être validé par le super-administrateur avant de recruter.')
                return redirect('hotel_list')
            raise PermissionDenied
        return view(request, *args, **kwargs)
    return inner


# ================================================================ offres d'emploi (publiques)
def job_board(request):
    offers = (JobOffer.objects.visible().select_related('hotel').annotate(n_app=Count('applications'))
              .order_by('-created_at'))
    role, city, ctype = request.GET.get('role', ''), request.GET.get('city', ''), request.GET.get('contrat', '')
    q = (request.GET.get('q') or '').strip()
    mine = request.user.is_authenticated and request.user.role in STAFF_ROLES
    if role == '' and mine and request.GET.get('tous') is None and 'role' not in request.GET:
        role = request.user.role                       # par défaut : les offres de mon métier
    if role:
        offers = offers.filter(role=role)
    if city:
        offers = offers.filter(hotel__city=city)
    if ctype:
        offers = offers.filter(contract_type=ctype)
    if q:
        offers = offers.filter(Q(title__icontains=q) | Q(description__icontains=q) | Q(hotel__name__icontains=q))
    applied = set()
    if mine:
        applied = set(Application.objects.filter(candidate=request.user).exclude(status=Application.WITHDRAWN)
                      .values_list('offer_id', flat=True))
    page, page_query = paginate(request, offers, 12)
    return render(request, 'recruit/job_board.html', {
        'page': page, 'page_query': page_query, 'role': role, 'city': city, 'ctype': ctype, 'q': q,
        'applied': applied, 'roles': [(r, ROLE_LABELS[r]) for r in STAFF_ROLES],
        'cities': JobOffer.objects.visible().values_list('hotel__city', flat=True).distinct().order_by('hotel__city'),
        'contracts': Contract.TYPE_CHOICES})


def job_detail(request, pk):
    offer = get_object_or_404(JobOffer.objects.select_related('hotel'), pk=pk)
    managing = request.user.is_authenticated and offer.hotel in R.recruiter_hotels(request.user)
    if not (offer.status == JobOffer.OPEN and offer.hotel.is_public) and not managing:
        raise Http404
    ok, why = R.can_apply(request.user, offer) if request.user.is_authenticated else (False, '')
    form = ApplyForm(request.POST or None)
    if request.method == 'POST':
        if not request.user.is_authenticated:
            return redirect(f"{reverse('login')}?next={request.path}")
        if form.is_valid():
            try:
                R.apply(request.user, offer, form.cleaned_data['cover_letter'])
            except ValidationError as e:
                messages.error(request, e.messages[0])
            else:
                messages.success(request, 'Candidature envoyée. Vous serez prévenu de chaque étape.')
                return redirect('my_applications')
    fit = None
    if request.user.is_authenticated and request.user.is_hotel_staff and request.user.role == offer.role \
            and not managing:
        from gestion_ia.matching import match
        fit = match(request.user, offer)
    return render(request, 'recruit/job_detail.html', {
        'offer': offer, 'can_apply': ok, 'why': why, 'form': bootstrapify(form), 'managing': managing, 'fit': fit,
        'others': JobOffer.objects.visible().filter(hotel=offer.hotel).exclude(pk=offer.pk)[:4]})


# ================================================================ côté candidat
@professional_required
def my_applications(request):
    apps = (Application.objects.filter(candidate=request.user).select_related('offer__hotel')
            .order_by('-updated_at'))
    return render(request, 'recruit/my_applications.html', {'apps': apps})


@professional_required
@require_POST
def application_withdraw(request, pk):
    app = get_object_or_404(Application, pk=pk, candidate=request.user)
    try:
        R.withdraw(app)
        messages.success(request, 'Candidature retirée.')
    except ValidationError as e:
        messages.error(request, e.messages[0])
    return redirect('my_applications')


@professional_required
def my_proposals(request):
    for p in JobProposal.objects.filter(candidate=request.user, status=JobProposal.PENDING):
        if p.is_expired:
            p.status = JobProposal.EXPIRED
            p.save(update_fields=['status'])
    return render(request, 'recruit/my_proposals.html', {
        'proposals': JobProposal.objects.filter(candidate=request.user).select_related('hotel')})


@professional_required
@require_POST
def proposal_answer(request, pk, decision):
    p = get_object_or_404(JobProposal, pk=pk, candidate=request.user)
    try:
        if decision == 'accept':
            R.accept(p)
            messages.success(request, f'Bienvenue chez {p.hotel.name} ! Votre espace de travail est ouvert.')
            return redirect('dashboard')
        if decision == 'decline':
            R.decline(p)
            messages.success(request, 'Proposition déclinée. Le recruteur est prévenu.')
        else:
            raise Http404
    except ValidationError as e:
        messages.error(request, e.messages[0])
    return redirect('my_proposals')


@professional_required
def my_profile(request):
    profile = R.profile_of(request.user)
    form = StaffProfileForm(request.POST or None, request.FILES or None, instance=profile)
    exps = ExperienceFormSet(request.POST or None, instance=profile, prefix='exp')
    if request.method == 'POST' and form.is_valid() and exps.is_valid():
        with transaction.atomic():
            form.save()
            exps.save()
        messages.success(request, 'Profil enregistré.')
        return redirect('my_profile')
    for f in exps.forms:
        bootstrapify(f)
    return render(request, 'recruit/my_profile.html', {'form': bootstrapify(form), 'exps': exps, 'profile': profile})


@login_required
def cv_download(request, pk):
    """CV d'un candidat : pour lui-même, pour un recruteur qui peut le voir, ou le super-administrateur."""
    profile = get_object_or_404(StaffProfile, user_id=pk)
    u = request.user
    allowed = (u.pk == pk or u.is_superuser
               or (R.is_recruiter(u) and R.visible_candidates(u).filter(pk=pk).exists()))
    if not allowed or not profile.cv:
        raise Http404
    return FileResponse(profile.cv.open('rb'), content_type='application/pdf',
                        filename=f'CV-{profile.user.nom}-{profile.user.prenom}.pdf')


# ================================================================ côté recruteur
@recruiter_required
def offers(request):
    hotels = R.recruiter_hotels(request.user)
    qs = (JobOffer.objects.filter(hotel__in=hotels, role__in=R.recruitable_roles(request.user))
          .select_related('hotel')
          .annotate(n_app=Count('applications', filter=~Q(applications__status=Application.WITHDRAWN)),
                    n_new=Count('applications', filter=Q(applications__status=Application.APPLIED)))
          .order_by('-created_at'))
    status = request.GET.get('statut', '')
    if status:
        qs = qs.filter(status=status)
    page, page_query = paginate(request, qs, 20)
    pending_hotels = request.user.managed_hotels().exclude(status='approved') if request.user.role == 'admin' else []
    return render(request, 'recruit/offers.html', {
        'page': page, 'page_query': page_query, 'status': status, 'statuses': JobOffer.STATUS_CHOICES,
        'hotels': hotels, 'pending_hotels': pending_hotels,
        'proposals_pending': JobProposal.objects.filter(hotel__in=hotels, status=JobProposal.PENDING).count()})


def _my_offer(request, pk):
    return get_object_or_404(JobOffer.objects.select_related('hotel'), pk=pk,
                             hotel__in=R.recruiter_hotels(request.user), role__in=R.recruitable_roles(request.user))


@recruiter_required
def offer_form(request, pk=None):
    offer = _my_offer(request, pk) if pk else None
    if offer is None and not R.recruiter_hotels(request.user).exists():
        messages.warning(request, 'Votre hôtel doit être validé par le super-administrateur avant de recruter.')
        return redirect('recruit_offers')
    form = JobOfferForm(request.POST or None, instance=offer, recruiter=request.user)
    if request.method == 'POST' and form.is_valid():
        o = form.save(commit=False)
        if not o.pk:
            o.created_by = request.user
        o.save()
        messages.success(request, 'Offre publiée : les professionnels sans emploi la voient.'
                         if o.status == JobOffer.OPEN else 'Offre enregistrée.')
        return redirect('recruit_offer', pk=o.pk)
    return render(request, 'recruit/offer_form.html', {'form': bootstrapify(form), 'offer': offer})


PIPELINE = [(Application.APPLIED, 'Reçues'), (Application.SHORTLISTED, 'Présélection'),
            (Application.INTERVIEW, 'Entretien'), (Application.OFFER, 'Proposition'), (Application.HIRED, 'Embauchés'),
            (Application.REJECTED, 'Non retenues')]


@recruiter_required
def offer_detail(request, pk):
    from gestion_ia.matching import rank_candidates, recommended_for
    offer = _my_offer(request, pk)
    apps = list(offer.applications.exclude(status=Application.WITHDRAWN).select_related('candidate',
                                                                                         'candidate__staff_profile'))
    scores = {u.pk: m for u, m in rank_candidates(offer, [a.candidate for a in apps])}
    for a in apps:
        a.match = scores.get(a.candidate_id)
    by_score = lambda a: -(a.match.score if a.match else 0)          # noqa: E731
    columns = [{'key': k, 'label': label, 'apps': sorted((a for a in apps if a.status == k), key=by_score)}
               for k, label in PIPELINE]
    recommended = recommended_for(offer, 5) if offer.status == JobOffer.OPEN else []
    return render(request, 'recruit/offer_detail.html', {'offer': offer, 'columns': columns, 'recommended': recommended,
                                                         'interview_form': InterviewForm(), 'total': len(apps)})


@recruiter_required
@require_POST
def application_move(request, pk):
    app = get_object_or_404(Application.objects.select_related('offer__hotel', 'candidate'), pk=pk,
                            offer__hotel__in=R.recruiter_hotels(request.user),
                            offer__role__in=R.recruitable_roles(request.user))
    status = request.POST.get('status')
    interview_at = None
    if status == Application.INTERVIEW:
        f = InterviewForm(request.POST)
        if not f.is_valid():
            messages.error(request, 'Choisissez la date et l\'heure de l\'entretien.')
            return redirect(safe_next(request, reverse('recruit_offer', args=[app.offer_id])))
        interview_at = f.cleaned_data['interview_at']
    if request.POST.get('note') is not None:
        app.note = request.POST.get('note', '')[:2000]
        app.save(update_fields=['note', 'updated_at'])
        if not status:
            messages.success(request, 'Note enregistrée.')
            return redirect(safe_next(request, reverse('recruit_offer', args=[app.offer_id])))
    try:
        R.move_application(app, status, interview_at)
        messages.success(request, f'{app.candidate.full_name} : {app.get_status_display().lower()}.')
    except ValidationError as e:
        messages.error(request, e.messages[0])
    return redirect(safe_next(request, reverse('recruit_offer', args=[app.offer_id])))


@recruiter_required
def talent(request):
    """Annuaire des professionnels sans emploi des métiers que je recrute."""
    roles = R.recruitable_roles(request.user)
    qs = (R.job_seekers().filter(role__in=roles).select_related('staff_profile')
          .order_by('-staff_profile__updated_at', 'nom'))
    role, city, q = request.GET.get('role', ''), (request.GET.get('ville') or '').strip(), (request.GET.get('q') or '').strip()
    exp, available = request.GET.get('exp', ''), request.GET.get('dispo', '')
    if role in roles:
        qs = qs.filter(role=role)
    if city:
        qs = qs.filter(Q(staff_profile__city__icontains=city) | Q(staff_profile__mobile=True))
    if q:
        qs = qs.filter(name_query(q) | Q(staff_profile__skills__icontains=q) | Q(staff_profile__headline__icontains=q))
    if exp.isdigit():
        qs = qs.filter(staff_profile__years_experience__gte=int(exp))
    if available == '1':
        qs = qs.filter(Q(staff_profile__available_from__isnull=True)
                       | Q(staff_profile__available_from__lte=timezone.localdate()))
    # classement par compatibilité avec une de mes offres (matching, gestion_ia/matching.py)
    my_offers = list(JobOffer.objects.visible().filter(hotel__in=R.recruiter_hotels(request.user), role__in=roles)
                     .select_related('hotel').order_by('title'))
    sel = next((o for o in my_offers if str(o.pk) == request.GET.get('offre', '')), None)
    if sel:
        from gestion_ia.matching import rank_candidates
        ranked = rank_candidates(sel, qs.filter(role=sel.role))
        for u, m in ranked:
            u.match = m
        qs = [u for u, _ in ranked]
    page, page_query = paginate(request, qs, 18)
    return render(request, 'recruit/talent.html', {
        'page': page, 'page_query': page_query, 'role': role, 'city': city, 'q': q, 'exp': exp,
        'available': available, 'roles': [(r, ROLE_LABELS[r]) for r in roles], 'today': timezone.localdate(),
        'my_offers': my_offers, 'sel': sel})


def _candidate(request, pk):
    return get_object_or_404(R.visible_candidates(request.user).select_related('staff_profile'), pk=pk)


@recruiter_required
def candidate(request, pk):
    person = _candidate(request, pk)
    hotels = R.recruiter_hotels(request.user)
    return render(request, 'recruit/candidate.html', {
        'person': person, 'profile': R.profile_of(person),
        'apps': person.applications.filter(offer__hotel__in=hotels).select_related('offer'),
        'proposals': person.job_proposals.filter(hotel__in=hotels),
        'history': person.employments.select_related('hotel')})


@recruiter_required
def proposal_new(request, pk):
    person = _candidate(request, pk)
    if person.hotel_id:
        messages.error(request, f'{person.full_name} travaille déjà dans un hôtel.')
        return redirect('recruit_candidate', pk=pk)
    app = None
    if request.GET.get('candidature', '').isdigit():
        app = get_object_or_404(Application, pk=request.GET['candidature'], candidate=person,
                                offer__hotel__in=R.recruiter_hotels(request.user))
    initial = {}
    if app:
        o = app.offer
        initial = {'hotel': o.hotel_id, 'position': o.title, 'contract_type': o.contract_type,
                   'base_salary': o.salary_max or o.salary_min, 'start_date': o.start_date}
    profile = R.profile_of(person)
    if not initial.get('base_salary') and profile.desired_salary:
        initial['base_salary'] = profile.desired_salary
    form = ProposalForm(request.POST or None, recruiter=request.user, initial=initial,
                        instance=JobProposal(candidate=person, role=person.role, sent_by=request.user,
                                             application=app))
    if request.method == 'POST' and form.is_valid():
        try:
            R.send_proposal(form.save(commit=False))
        except ValidationError as e:
            form.add_error(None, e.messages[0])
        else:
            messages.success(request, f'Proposition envoyée à {person.full_name}.')
            return redirect('recruit_proposals')
    return render(request, 'recruit/proposal_form.html', {'form': bootstrapify(form), 'person': person, 'app': app})


@recruiter_required
def proposals_sent(request):
    qs = (JobProposal.objects.filter(hotel__in=R.recruiter_hotels(request.user),
                                     role__in=R.recruitable_roles(request.user))
          .select_related('candidate', 'hotel'))
    page, page_query = paginate(request, qs, 20)
    return render(request, 'recruit/proposals_sent.html', {'page': page, 'page_query': page_query,
                                                           'today': timezone.localdate()})


@recruiter_required
@require_POST
def proposal_cancel(request, pk):
    p = get_object_or_404(JobProposal, pk=pk, hotel__in=R.recruiter_hotels(request.user), status=JobProposal.PENDING)
    p.status = JobProposal.CANCELLED
    p.save(update_fields=['status'])
    R.notify([p.candidate], f'{p.hotel.name} a retiré sa proposition « {p.position} ».')
    messages.success(request, 'Proposition annulée.')
    return redirect('recruit_proposals')


# ================================================================ tableau de bord du demandeur d'emploi
def seeker_dashboard(request):
    user = request.user
    profile = R.profile_of(user)
    proposals = JobProposal.objects.filter(candidate=user, status=JobProposal.PENDING).select_related('hotel')
    apps = Application.objects.filter(candidate=user).select_related('offer__hotel').order_by('-updated_at')[:6]
    from gestion_ia.matching import rank_offers
    matching = rank_offers(user, list(JobOffer.objects.visible().filter(role=user.role).select_related('hotel')
                                      .exclude(applications__candidate=user)))[:6]
    return render(request, 'dashboards/seeker.html', {
        'profile': profile, 'proposals': proposals, 'apps': apps, 'matching': matching,
        'notes': list(user.notifications.filter(is_read=False)[:6]),
        'past': user.employments.select_related('hotel')[:3]})
