"""Readiness checks for the actual mail protocols, including trusted TLS."""
import imaplib
import smtplib
import ssl
import urllib.request


def check_mail(host, ca_file=None):
    context = ssl.create_default_context(cafile=ca_file)
    with smtplib.SMTP(host, 25, timeout=20) as smtp:
        smtp.ehlo()
        if smtp.has_extn('auth'):
            raise RuntimeError('Port 25 must not advertise password authentication.')
    with smtplib.SMTP(host, 587, timeout=20) as smtp:
        smtp.ehlo()
        if smtp.has_extn('auth') or not smtp.has_extn('starttls'):
            raise RuntimeError('Submission must require TLS before authentication.')
        smtp.starttls(context=context)
        smtp.ehlo()
        if not smtp.has_extn('auth'):
            raise RuntimeError('Submission authentication is unavailable after TLS.')
    with smtplib.SMTP_SSL(host, 465, timeout=20, context=context) as smtp:
        smtp.ehlo()
        if not smtp.has_extn('auth'):
            raise RuntimeError('TLS submission authentication is unavailable.')
    with imaplib.IMAP4_SSL(host, 993, ssl_context=context, timeout=20) as imap:
        if imap.capability()[0] != 'OK':
            raise RuntimeError('IMAPS is unavailable.')
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}),
                                         urllib.request.HTTPSHandler(context=context))
    with opener.open('https://'+host+'/web/', timeout=30) as response:
        if response.status != 200:
            raise RuntimeError('Webmail HTTPS is unavailable.')
