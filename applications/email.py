import mimetypes
import os

from django.http import HttpResponse
from django.template.loader import get_template
from django.conf import settings
from django.core.exceptions import ValidationError
from wagov_utils.components.utils.email import (
    TemplateEmailBase as WagovTemplateEmailBase,
    email_log,
)
# from ledger.accounts.models import EmailUser
from ledger_api_client.ledger_models import EmailUserRO as EmailUser
from ledger_api_client.managed_models import SystemUser, SystemGroup
from applications.models import Referral
from confy import env
from applications import models
from approvals import models as approval_models
from django.core.files import File
from django.core.files.base import ContentFile
from datetime import date, timedelta

import hashlib
import datetime
"""
Email Delivery will only work when EMAIL_DELIVERY is switched on.  To accidently stop invalid emails going out to end users.
If your local developement area doesn't have a email catch all setup you can use the override flag 'OVERRIDE_EMAIL' to send all email generated to a specfic address.

To enable the variable please add them to your .env

eg.

EMAIL_DELIVERY=on
OVERRIDE_EMAIL=jason.moore@dpaw.wa.gov.au

"""


class StatdevTemplateEmailBase(WagovTemplateEmailBase):
    html_template = 'email-dpaw-template.html'
    txt_template = None


def sendHtmlEmail(to,subject,context,template,cc,bcc,from_email,attachment1=None):

    email_delivery = env('EMAIL_DELIVERY', 'off')
    override_email = env('OVERRIDE_EMAIL', None)

    context['default_url'] = env('DEFAULT_URL', '')
    context['default_url_internal'] = env('DEFAULT_URL_INTERNAL', '')
    log_hash = int(hashlib.sha1(str(datetime.datetime.now()).encode('utf-8')).hexdigest(), 16) % (10 ** 8)
    if email_delivery != 'on':
        print ("EMAIL DELIVERY IS OFF NO EMAIL SENT -- applications/email.py ")
        return False

    if template is None:
        raise ValidationError('Invalid Template')
    if to is None:
        raise ValidationError('Invalid Email')
    if subject is None:
        raise ValidationError('Invalid Subject')

    if from_email is None:
        if settings.DEFAULT_FROM_EMAIL:
            from_email = settings.DEFAULT_FROM_EMAIL
        else:
            from_email = 'jason.moore@dpaw.wa.gov.au'

    context['version'] = settings.APPLICATION_VERSION_NO
    # Custom Email Body Template
    context['body'] = get_template(template).render(context)

    if override_email is not None:
        to = override_email.split(",")
        if cc:
            cc = override_email.split(",")
        if bcc:
            bcc = override_email.split(",")
    
    if isinstance(to, str):
        to = [to]
    if not to:
        raise ValidationError('Invalid Email')

    attachments = []
    if attachment1:
        filename = os.path.basename(attachment1)
        mimetype, _ = mimetypes.guess_type(filename)
        with open(attachment1, 'rb') as attachment:
            attachments.append((filename, attachment.read(), mimetype))

    email = StatdevTemplateEmailBase(subject=subject)
    last_message = None
    all_sent = True
    for to_email in to:
        message = email.send(
            [to_email],
            from_address=from_email,
            context=context,
            attachments=attachments,
            cc=cc,
            bcc=bcc,
        )
        if message is None:
            all_sent = False
        else:
            last_message = message

    if 'app' in context and last_message is not None:
       eml_content = last_message.message().as_bytes()
       #file_name = settings.BASE_DIR+"/private-media/tmp/"+str(log_hash)+".msg"
       #with open(file_name, "wb") as outfile:
       #   outfile.write(eml_content)


       #f = open(file_name, "r")
#       print(f.read())
       print ("CLASS")
       print (":"+ context['app'].__class__.__name__+":")
       if context['app'].__class__.__name__ == 'Compliance':
             print ("LOADING")
             doc = models.Record()
             doc.upload.save(str(log_hash)+'.eml', ContentFile(eml_content), save=False)
             doc.name = str(log_hash)+'.eml'
             doc.file_group = 2007
             doc.file_group_ref_id = context['app'].id
             doc.extension = '.eml'
             doc.save()
           
             approval = approval_models.Approval.objects.get(id=context['app'].approval_id)
             comms = approval_models.CommunicationApproval.objects.create(approval=approval,comms_type=2,comms_to=str(to), comms_from=from_email, subject=subject, details='see attachment')
             comms.records.add(doc)
             comms.save()
       elif context['app'].__class__.__name__ == 'Approval':
             doc = models.Record()
             doc.upload.save(str(log_hash)+'.eml', ContentFile(eml_content), save=False)
             doc.name = str(log_hash)+'.eml'
             doc.file_group = 2007
             doc.file_group_ref_id = context['app'].id
             doc.extension = '.eml'
             doc.save()

             comms = approval_models.CommunicationApproval.objects.create(approval=context['app'],comms_type=2,comms_to=str(to), comms_from=from_email, subject=subject, details='see attachment')
             comms.records.add(doc)
             comms.save()
       else:
             doc = models.Record()
             doc.upload.save(str(log_hash)+'.eml', ContentFile(eml_content), save=False)
             doc.name = str(log_hash)+'.eml'
             doc.file_group = 2003
             doc.file_group_ref_id = context['app'].id
             doc.extension = '.eml'
             doc.save()

             comms = models.Communication.objects.create(application=context['app'],comms_type=2,comms_to=str(to), comms_from=from_email, subject=subject, details='see attachment')
             comms.records.add(doc)
             comms.save()
    return all_sent
#TODO change to system users groups
def emailGroup(subject,context,template,cc,bcc,from_email,group):
    group_object = SystemGroup.objects.get(name=group)
    users_in_group_ids = group_object.get_system_group_member_ids()
    UsersInGroup = SystemUser.objects.filter(ledger_id__in=users_in_group_ids)
    for person in UsersInGroup:
        context['person'] = person
        sendHtmlEmail([person.email],subject,context,template,cc,bcc,from_email)


def emailApplicationReferrals(application_id,subject,context,template,cc,bcc,from_email):

    context['default_url'] = env('DEFAULT_URL', '')
    ApplicationReferrals = Referral.objects.filter(application=application_id)
    for Referee in ApplicationReferrals:
        referee = SystemUser.objects.get(ledger_id=Referee.referee)
        context['person'] = referee
        context['application_id'] = application_id
        sendHtmlEmail([referee.email],subject,context,template,cc,bcc,from_email)
        Referee.sent_date = date.today() 
        Referee.expire_date = Referee.sent_date + timedelta(days=Referee.period)
        Referee.save()
