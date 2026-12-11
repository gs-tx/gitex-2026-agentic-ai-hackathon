"""
Bilingual (English / Arabic), right-to-left aware chat interface for a
Future Vision hackathon agent. Participants point it at their deployed
AgentCore Runtime and sign in with Amazon Cognito.

Configuration comes from web_config.json (written by the commands on the
"Add a Web UI" page) or from environment variables:
    COGNITO_WEB_CLIENT_ID  public app client (no secret, USER_PASSWORD_AUTH)
    AGENT_RUNTIME_ARN      ARN of your deployed AgentCore Runtime

Security model:
- Sign-in is required. The app verifies the Cognito access token with
  GetUser before every agent call and fails closed if it is missing,
  expired, or the configuration is incomplete.
- The verified Cognito user id (sub) is sent as actor_id, so memory is
  scoped per user.
- The person you act as is chosen from the citizens table after sign-in and sent as
  citizen_id. Documents are ticked from the samples/ folder of the documents bucket or
  uploaded to uploads/. Table and bucket names are read from SSM under /app/workshop/govease/.
- The agent is called with your local AWS credentials (SigV4), so keep the
  app on your own machine: bind it to 127.0.0.1 as shown below.

Run locally:
    pip install streamlit boto3
    streamlit run app.py --server.address 127.0.0.1 --server.port 8501
"""

import json
import os
import uuid

import boto3
import streamlit as st

REGION = os.environ.get("AWS_REGION", "us-west-2")

STRINGS = {
    "en": {
        "title": "Future Vision Assistant",
        "welcome": "Hello. How can I help you today?",
        "input": "Type your message",
        "signin": "Sign in",
        "email": "Email",
        "password": "Password",
        "new_password": "Choose a new password",
        "set_password": "Set password",
        "logout": "Sign out",
        "config_missing": "The web interface is not configured. Create web_config.json as described on the Add a Web UI page.",
        "session_expired": "Your session has expired. Sign in again.",
        "who": "Who are you?",
        "who_prompt": "Choose a person",
        "who_needed": "Choose who you are in the sidebar to start chatting.",
        "docs": "Documents",
        "docs_samples": "Sample documents",
        "docs_upload": "Upload your own (PDF, PNG, JPG)",
        "docs_sent": "Documents sent",
        "plan": "Plan",
        "step": "Step",
        "fee": "Fee",
        "days": "Days",
        "status": "Status",
        "total_cost": "Total cost",
        "finish": "Expected finish",
        "days_unit": "days",
        "na": "not available",
        "excluded": "The total excludes",
        "hold": "On hold",
        "todo": "To do",
        "doc_labels": {
            "national-id": "National ID",
            "business-license": "Business licence",
            "tax-clearance-certificate": "Tax clearance certificate",
            "insurance-certificate": "Insurance certificate",
            "lease-contract": "Lease contract",
            "vehicle-title": "Vehicle title",
        },
    },
    "ar": {
        "title": "مساعد المستقبل",
        "welcome": "مرحبا. كيف يمكنني مساعدتك اليوم؟",
        "input": "اكتب رسالتك",
        "signin": "تسجيل الدخول",
        "email": "البريد الإلكتروني",
        "password": "كلمة المرور",
        "new_password": "اختر كلمة مرور جديدة",
        "set_password": "تعيين كلمة المرور",
        "logout": "تسجيل الخروج",
        "config_missing": "واجهة الويب غير مهيأة. أنشئ الملف web_config.json كما هو موضح في صفحة إضافة واجهة ويب.",
        "session_expired": "انتهت صلاحية الجلسة. سجّل الدخول مرة أخرى.",
        "who": "من أنت؟",
        "who_prompt": "اختر شخصاً",
        "who_needed": "اختر هويتك من الشريط الجانبي لبدء المحادثة.",
        "docs": "المستندات",
        "docs_samples": "مستندات نموذجية",
        "docs_upload": "ارفع مستنداتك (PDF أو PNG أو JPG)",
        "docs_sent": "المستندات المرسلة",
        "plan": "الخطة",
        "step": "الخطوة",
        "fee": "الرسوم",
        "days": "الأيام",
        "status": "الحالة",
        "total_cost": "التكلفة الإجمالية",
        "finish": "موعد الانتهاء المتوقع",
        "days_unit": "يوماً",
        "na": "غير متاح",
        "excluded": "لا يشمل الإجمالي",
        "hold": "معلّقة",
        "todo": "مطلوبة",
        "doc_labels": {
            "national-id": "الهوية الوطنية",
            "business-license": "الرخصة التجارية",
            "tax-clearance-certificate": "شهادة براءة الذمة الضريبية",
            "insurance-certificate": "شهادة التأمين",
            "lease-contract": "عقد الإيجار",
            "vehicle-title": "سند ملكية المركبة",
        },
    },
}


def load_config() -> dict:
    """Load the web client id and runtime ARN from web_config.json or the environment."""
    config = {}
    path = os.environ.get("WEB_CONFIG", "web_config.json")
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as handle:
            config = json.load(handle)
    config["client_id"] = config.get("client_id") or os.environ.get("COGNITO_WEB_CLIENT_ID", "")
    config["runtime_arn"] = config.get("runtime_arn") or os.environ.get("AGENT_RUNTIME_ARN", "")
    return config


def apply_direction(lang: str) -> None:
    """Apply right-to-left layout for Arabic."""
    if lang == "ar":
        st.markdown(
            "<style>.stApp { direction: rtl; text-align: right; }</style>",
            unsafe_allow_html=True,
        )


def cognito():
    return boto3.client("cognito-idp", region_name=REGION)


def verified_user(access_token: str):
    """Return the Cognito user id (sub) for a valid access token, or None.

    GetUser is validated by Cognito itself, so an expired, revoked, or forged
    token is rejected here rather than trusted.
    """
    if not access_token:
        return None
    try:
        user = cognito().get_user(AccessToken=access_token)
    except Exception:  # noqa: BLE001 - any failure means "not signed in"
        return None
    attributes = {a["Name"]: a["Value"] for a in user.get("UserAttributes", [])}
    return attributes.get("sub")


def finish_sign_in(result: dict) -> bool:
    """Store the tokens only after Cognito has verified them."""
    access_token = (result or {}).get("AccessToken")
    sub = verified_user(access_token)
    if not sub:
        return False
    st.session_state["access_token"] = access_token
    st.session_state["actor_id"] = sub
    st.session_state["session_id"] = str(uuid.uuid4())
    st.session_state.pop("challenge", None)
    return True


def sign_in(config: dict, email: str, password: str) -> bool:
    try:
        resp = cognito().initiate_auth(
            ClientId=config["client_id"],
            AuthFlow="USER_PASSWORD_AUTH",
            AuthParameters={"USERNAME": email, "PASSWORD": password},
        )
    except Exception as exc:  # noqa: BLE001
        st.error(str(exc))
        return False
    if resp.get("ChallengeName") == "NEW_PASSWORD_REQUIRED":
        st.session_state["challenge"] = {"session": resp["Session"], "username": email}
        return False
    return finish_sign_in(resp.get("AuthenticationResult"))


def complete_new_password(config: dict, new_password: str) -> bool:
    challenge = st.session_state.get("challenge", {})
    try:
        resp = cognito().respond_to_auth_challenge(
            ClientId=config["client_id"],
            ChallengeName="NEW_PASSWORD_REQUIRED",
            Session=challenge.get("session", ""),
            ChallengeResponses={
                "USERNAME": challenge.get("username", ""),
                "NEW_PASSWORD": new_password,
            },
        )
    except Exception as exc:  # noqa: BLE001
        st.error(str(exc))
        return False
    return finish_sign_in(resp.get("AuthenticationResult"))


def ssm_value(name: str) -> str:
    """Read one resource identifier from Parameter Store (never hardcode names or ARNs)."""
    ssm = boto3.client("ssm", region_name=REGION)
    return ssm.get_parameter(Name=f"/app/workshop/govease/{name}")["Parameter"]["Value"]
@st.cache_data(ttl=300)
def list_citizens() -> list[dict]:
    """People the signed-in user can act as: id, name and saved language."""
    table = boto3.resource("dynamodb", region_name=REGION).Table(ssm_value("citizens-table"))
    items = table.scan(ProjectionExpression="citizen_id, #n, #l",
                       ExpressionAttributeNames={"#n": "name", "#l": "language"}).get("Items", [])
    return sorted(items, key=lambda c: c["citizen_id"])
@st.cache_data(ttl=300)
def list_samples() -> list[str]:
    """Keys of the sample documents in the documents bucket (samples/*.pdf)."""
    s3 = boto3.client("s3", region_name=REGION)
    resp = s3.list_objects_v2(Bucket=ssm_value("documents-bucket"), Prefix="samples/")
    return [o["Key"] for o in resp.get("Contents", []) if o["Key"].lower().endswith(".pdf")]
def upload_documents(files) -> list[str]:
    """Upload files once each to uploads/<user>/ and return their S3 keys."""
    done = st.session_state.setdefault("uploaded", {})
    for f in files:
        marker = f"{f.name}:{f.size}"
        if marker not in done:
            key = f"uploads/{st.session_state['actor_id']}/{uuid.uuid4().hex[:8]}-{os.path.basename(f.name)}"
            boto3.client("s3", region_name=REGION).put_object(
                Bucket=ssm_value("documents-bucket"), Key=key, Body=f.getvalue())
            done[marker] = key
    return [done[f"{f.name}:{f.size}"] for f in files]
def invoke_agent(config: dict, prompt: str, citizen_id: str, document_keys: list[str]) -> dict:
    """Invoke the deployed AgentCore Runtime. Returns {"reply": text, "plan": dict or None}."""
    client = boto3.client("bedrock-agentcore", region_name=REGION)
    payload = json.dumps({
        "prompt": prompt,
        "actor_id": st.session_state["actor_id"],  # verified login: scopes memory
        "citizen_id": citizen_id,                  # chosen person: whose record to check
        "document_keys": document_keys,
        "session_id": st.session_state["session_id"],
    }).encode("utf-8")
    resp = client.invoke_agent_runtime(
        agentRuntimeArn=config["runtime_arn"],
        runtimeSessionId=st.session_state["session_id"],
        payload=payload,
    )
    body = resp["response"].read().decode("utf-8")
    try:
        data = json.loads(body)
    except json.JSONDecodeError:
        data = body
    return data if isinstance(data, dict) and "reply" in data else {"reply": str(data), "plan": None}
def render_plan(plan: dict, text: dict) -> None:
    """Show plan steps as a table, then total cost and finish time on their own lines."""
    st.markdown(f"**{text['plan']}**")
    rows = [{
        "#": step["order"],
        text["step"]: step["name"],
        text["fee"]: str(step["fee"]) if step.get("fee") is not None else text["na"],
        text["days"]: str(step["days"]) if step.get("days") is not None else text["na"],
        text["status"]: text["hold"] if step.get("status") == "HOLD" else text["todo"],
    } for step in plan["steps"]]
    st.table(rows)
    for step in plan["steps"]:
        if step.get("status") == "HOLD" and step.get("reason"):
            st.warning(f"{step['name']}: {step['reason']}")
    st.metric(text["total_cost"], plan["total_cost"])
    st.metric(text["finish"], f"{plan['total_days']} {text['days_unit']}")
    if plan.get("excluded_from_total"):
        st.caption(f"{text['excluded']}: {', '.join(plan['excluded_from_total'])}")
def pick_citizen(text: dict) -> str | None:
    """Sidebar: choose who is using the assistant. A change starts a fresh conversation."""
    people = {c["citizen_id"]: c for c in list_citizens()}
    chosen = st.sidebar.selectbox(
        text["who"], list(people), index=None, key="citizen_choice", placeholder=text["who_prompt"],
        format_func=lambda cid: f"{people[cid]['name']} ({cid})")
    if chosen != st.session_state.get("citizen_id"):
        st.session_state["citizen_id"] = chosen
        st.session_state["session_id"] = str(uuid.uuid4())
        st.session_state.pop("history", None)
    return chosen
def pick_documents(text: dict) -> list[str]:
    """Sidebar: tick sample documents and/or upload files; return the S3 keys to send."""
    keys = []
    st.sidebar.markdown(f"**{text['docs']}**")
    st.sidebar.caption(text["docs_samples"])
    for key in list_samples():
        stem = os.path.splitext(os.path.basename(key))[0]
        if st.sidebar.checkbox(text["doc_labels"].get(stem, stem), key=f"doc_{key}"):
            keys.append(key)
    files = st.sidebar.file_uploader(text["docs_upload"], key="doc_upload", type=["pdf", "png", "jpg", "jpeg"],
                                     accept_multiple_files=True)
    return keys + upload_documents(files)
def sign_in_form(config: dict, text: dict) -> None:
    st.subheader(text["signin"])
    if "challenge" in st.session_state:
        new_password = st.text_input(text["new_password"], type="password")
        if st.button(text["set_password"]) and new_password:
            if complete_new_password(config, new_password):
                st.rerun()
        return
    email = st.text_input(text["email"])
    password = st.text_input(text["password"], type="password")
    if st.button(text["signin"]) and email and password:
        if sign_in(config, email, password) or "challenge" in st.session_state:
            st.rerun()


def main() -> None:
    config = load_config()
    lang = st.sidebar.selectbox("Language / اللغة", ["en", "ar"], index=0)
    apply_direction(lang)
    text = STRINGS[lang]

    st.title(text["title"])

    # Fail closed: without a configured client and runtime, nothing is reachable.
    if not config["client_id"] or not config["runtime_arn"]:
        st.error(text["config_missing"])
        return

    if not st.session_state.get("access_token"):
        sign_in_form(config, text)
        return

    if st.sidebar.button(text["logout"]):
        st.session_state.clear()
        st.rerun()

    citizen_id = pick_citizen(text)
    if not citizen_id:
        st.info(text["who_needed"])
        return
    document_keys = pick_documents(text)
    if "history" not in st.session_state:
        st.session_state["history"] = [{"role": "assistant", "text": text["welcome"]}]
    for entry in st.session_state["history"]:
        with st.chat_message(entry["role"]):
            st.write(entry["text"])
            if entry.get("docs"):
                st.caption(f"{text['docs_sent']}: " + ", ".join(entry["docs"]))
            if entry.get("plan"):
                render_plan(entry["plan"], text)
    prompt = st.chat_input(text["input"])
    if prompt:
        # Re-verify the token on every call, so an expired session cannot reach the agent.
        if verified_user(st.session_state.get("access_token")) != st.session_state.get("actor_id"):
            st.session_state.clear()
            st.warning(text["session_expired"])
            return
        sent = {"role": "user", "text": prompt, "docs": [os.path.basename(k) for k in document_keys]}
        st.session_state["history"].append(sent)
        with st.chat_message("user"):
            st.write(prompt)
            if sent["docs"]:
                st.caption(f"{text['docs_sent']}: " + ", ".join(sent["docs"]))
        result = invoke_agent(config, prompt, citizen_id, document_keys)
        st.session_state["history"].append(
            {"role": "assistant", "text": result["reply"], "plan": result.get("plan")})
        with st.chat_message("assistant"):
            st.write(result["reply"])
            if result.get("plan"):
                render_plan(result["plan"], text)
if __name__ == "__main__":
    main()
