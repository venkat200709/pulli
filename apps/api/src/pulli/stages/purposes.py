import re

LOGS = "aws_cloudwatch_log_group"
HIDDEN = r"(?:passwords?|secrets?|credentials?|api keys?|access tokens?)"
SAFE = (
    rf"\b(?:keep|store|save|hold|hide|put)\w*\b[^.;]{{0,40}}\b{HIDDEN}\b(?! (?:policy|rules?))|"
    rf"\b{HIDDEN}\b[^.;]{{0,40}}\b(?:safe(?:ly)?|secure(?:ly)?|somewhere|rotat\w+)\b"
)
CHANGES = r"\brotat\w+|\bchang\w+ (?:it|them|the password)?\s*(?:every|each|once|by itself|regularly|automatically)\b"
SETS_WORK_OFF = r"\b(?:when|whenever|every|each|any|all|new|once|after|trigger\w*|automatically)\b"
ARRIVES = (
    r"\b(?:upload\w*|arriv\w+|(?:is|are|gets?) (?:added|saved|put|stored|dropped)|"
    r"new (?:files?|objects?|pictures?|images?|photos?|documents?|videos?|invoices?))\b"
)
WORKS_ON = r"\b(?:resiz|convert|thumbnail|compress|scan|process|transcod|shrink|watermark|extract|analy[sz])\w*"
STORE = r"\b(?:buckets?|s3|storage|files?|pictures?|images?|photos?|documents?|videos?)\b"
PUSHES = (
    r"\b(?:push\w*|commit\w*|merg\w+)\b[^.;]{0,20}\bcode\b|\bcode\b[^.;]{0,20}\b(?:pushed|committed|merged)\b|"
    r"\bci ?/ ?cd\b"
)
ROLLS_OUT = (
    r"\b(?:deploy\w*|roll\w*|releas\w+|put|goes|sent)\b[^.;]{0,20}\b(?:on|to|onto) (?:the |our |all )?servers?\b"
)
PURPOSES: tuple[tuple[tuple[str, ...], str, tuple[str, ...]], ...] = (
    (
        (
            r"\b(?:sign\w*[ -]?(?:up|in)|log\w*[ -]?in(?:to)?|logins?|registers?)\b",
            r"\b(?:users?|customers?|people|visitors?|members?|app|website)\b",
        ),
        r"\b(?:ssh|rdp|servers?|console|aws|databases?|vpn|iam|cognito|bastion|roles?|machines?|instances?)\b",
        ("aws_cognito_user_pool",),
    ),
    (
        (
            r"\bsend(?:s|ing)?\b[^.;]{0,30}\b(?:e-?mails?|newsletters?|mails?)\b",
            r"\b(?:domain|customers?|newsletters?|welcome|users?|subscribers?|members?)\b",
        ),
        r"\b(?:alert\w*|alarms?|above|fail\w*|errors?|ses|sesv2|sns|topics?|budgets?|cost|spend\w*)\b",
        ("aws_sesv2_email_identity",),
    ),
    ((r"\bdata ?warehouses?\b",), r"\b(?:snowflake|athena|redshift|bigquery)\b", ("aws_redshift_cluster",)),
    (
        (
            r"\bfirewall\b|\bsql injections?\b|\b(?:bad|malicious|evil) (?:traffic|requests?|bots?)\b",
            r"\b(?:web ?sites?|web ?apps?|web|sites?|apis?|bots?|sql injections?)\b",
        ),
        r"\bnetwork firewall\b|\bsecurity groups?\b|\bwaf\w*\b|\bports?\b|\bnetworkfirewall\w*",
        ("aws_wafv2_web_acl",),
    ),
    (
        (
            r"\bfargate\b|\b(?:docker|container)\b|\bcontainers\b|\bdockeri[sz]ed\b",
            r"\b(?:run\w*|host\w*|deploy\w*|serv\w+|start\w*)\b",
        ),
        r"\bapp ?runner\b|\bkubernetes\b|\be[ck]s\b|\bk8s\b|\bbatch\b|\blightsail\b|\blambdas?\b|\becr\b|"
        r"\bregistr\w+|\brepositor\w+|\bsagemaker\b|\bbeanstalk\b|\bec2\b|\bcodebuild\b|\bservers?\b",
        ("aws_ecs_cluster",),
    ),
    (
        (
            r"\b(?:rest|http|json|web|public)[ -]apis?\b|\bapis?\b",
            r"\b(?:lambdas?|functions?|serverless)\b",
        ),
        r"\bapi gateway\b|\bapp ?sync\b|\bgraphql\b|\bapi (?:calls?|keys?)\b|"
        r"\b(?:calls?|asks?|fetch\w*|from|quer(?:y|ies)|polls?) (?:an? |the |our )?(?:\w+ ){0,2}apis?\b",
        ("aws_apigatewayv2_api",),
    ),
    (
        (r"\bstatic (?:web ?)?(?:sites?|pages?)\b",),
        r"\b(?:lightsail|amplify|website configuration|public read)\b",
        ("aws_cloudfront_distribution",),
    ),
    (
        (
            r"\blogs\b",
            r"\b(?:one place|central\w*|collect\w*|gather\w*|together)\b",
            r"\b(?:servers?|apps?|applications?|machines?|services?)\b",
        ),
        r"\b(?:cloudtrail|access logs?|buckets?|s3|opensearch|audit\w*|cloudwatch)\b",
        (LOGS,),
    ),
    ((SAFE,), r"\b(?:secrets? ?manager|parameter store|ssm|vault)\b", ("aws_secretsmanager_secret",)),
    (
        (PUSHES, r"\b(?:buil[dt]\w*|test\w*|deploy\w*|releas\w+)\b"),
        r"\bcode ?(?:pipeline|build|deploy)\b|\bgithub actions\b|\bjenkins\b",
        ("aws_codepipeline",),
    ),
    (
        (WORKS_ON, ARRIVES, STORE),
        r"\b(?:lambdas?|functions?|servers?|glue|batch|containers?)\b",
        ("aws_lambda_function",),
    ),
)
A_LONG_TIME = r"\bfor (\d{1,4}|an?|one|two|three|five|six|seven|ten) (day|week|month|year)s?\b"
NUMBERS = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "five": 5, "six": 6, "seven": 7, "ten": 10}
DAYS = {"day": 1, "week": 7, "month": 30, "year": 365}
KEPT_FOR = (1, 3, 5, 7, 14, 30, 60, 90, 120, 150, 180, 365, 400, 545, 731, 1096, 1827, 2192, 2557, 2922, 3288, 3653)
OPEN_SERVICE = r"\b(?:public|internet|website|web ?site|web ?app|web service|visitors)\b"
IN_FRONT = r"\b(?:cloudfront|cdn|api gateway|app ?sync|load[ -]?balanc\w*|alb|nlb)\b"
STATIC = r"\bstatic\b|\bbuckets?\b|\bs3\b"
BALANCED = {"aws_ecs_cluster", "aws_wafv2_web_acl"}


def _sentences(request: str) -> list[str]:
    return re.split(r"[.;!?](?=\s|$)|\n", request)


def meant(request: str) -> list[tuple[str, str]]:
    found: dict[str, str] = {}
    for sentence in _sentences(request):
        for words, unless, kinds in PURPOSES:
            said = [re.search(item, sentence, re.IGNORECASE) for item in words]
            if all(said) and said[0] and not re.search(unless, request, re.IGNORECASE):
                found |= {kind: said[0][0][:200] for kind in kinds if kind not in found}
    if "aws_codepipeline" in found and re.search(ROLLS_OUT, request, re.IGNORECASE):
        found["aws_codedeploy_deployment_group"] = found["aws_codepipeline"]
    home = next((kind for kind in found if kind in BALANCED), "")
    if home and re.search(OPEN_SERVICE, request, re.IGNORECASE) and not re.search(IN_FRONT, request, re.IGNORECASE):
        still = home == "aws_wafv2_web_acl" and re.search(STATIC, request, re.IGNORECASE)
        found["aws_cloudfront_distribution" if still else "aws_lb"] = found[home]
    return list(found.items())


def days_kept(request: str) -> int | None:
    said = re.search(A_LONG_TIME, request, re.IGNORECASE)
    if said is None:
        return None
    number = int(said[1]) if said[1].isdigit() else NUMBERS[said[1].lower()]
    days = number * DAYS[said[2].lower()]
    return next((item for item in KEPT_FOR if item >= days), KEPT_FOR[-1])


def keeps_a_secret(request: str) -> bool:
    return "aws_secretsmanager_secret" in dict(meant(request)) and not re.search(
        r"\bpassword (?:policy|rules?)\b|\b(?:strong|long) passwords?\b", request, re.IGNORECASE
    )


def comes_in(request: str) -> bool:
    return any(
        re.search(ARRIVES, part, re.IGNORECASE)
        and re.search(STORE, part, re.IGNORECASE)
        and (re.search(SETS_WORK_OFF, part, re.IGNORECASE) or re.search(WORKS_ON, part, re.IGNORECASE))
        for part in _sentences(request)
    )


def gaps(request: str) -> list[str]:
    found: list[str] = []
    if re.search(SAFE, request, re.IGNORECASE) and re.search(CHANGES, request, re.IGNORECASE):
        found.append("a secret that changes by itself")
    return found
