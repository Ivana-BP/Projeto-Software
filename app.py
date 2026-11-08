import os
from datetime import datetime, date, time

from dotenv import load_dotenv
from flask import Flask, render_template, request, redirect, url_for, flash
from flask_login import (
    LoginManager, UserMixin, login_user, logout_user,
    login_required, current_user
)
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import CheckConstraint
from werkzeug.security import generate_password_hash, check_password_hash

load_dotenv()

app = Flask(__name__)
app.config["SECRET_KEY"] = os.getenv("SECRET_KEY", "dev-key-change-me")
app.config["SQLALCHEMY_DATABASE_URI"] = os.getenv(
    "DATABASE_URL", "sqlite:///tempo_em_foco.db"
)
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

db = SQLAlchemy(app)
login_manager = LoginManager(app)
login_manager.login_view = "login"
login_manager.login_message = "Entre na sua conta para acessar essa página."
login_manager.login_message_category = "info"


class Usuario(UserMixin, db.Model):
    __tablename__ = "usuario"

    id_usuario = db.Column(db.Integer, primary_key=True)
    nome = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(150), unique=True, nullable=False, index=True)
    senha_hash = db.Column(db.String(255), nullable=False)
    data_cadastro = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)

    tarefas = db.relationship(
        "Tarefa", backref="usuario", cascade="all, delete-orphan"
    )
    disponibilidades = db.relationship(
        "Disponibilidade", backref="usuario", cascade="all, delete-orphan"
    )
    pausas = db.relationship(
        "PausaDisponibilidade", backref="usuario", cascade="all, delete-orphan"
    )
    sugestoes = db.relationship(
        "SugestaoReorganizacao", backref="usuario", cascade="all, delete-orphan"
    )

    def get_id(self):
        return str(self.id_usuario)


class Tarefa(db.Model):
    __tablename__ = "tarefa"

    id_tarefa = db.Column(db.Integer, primary_key=True)
    id_usuario = db.Column(
        db.Integer, db.ForeignKey("usuario.id_usuario"), nullable=False, index=True
    )
    titulo = db.Column(db.String(150), nullable=False)
    descricao = db.Column(db.Text)

    prazo = db.Column(db.DateTime, nullable=False)

    data_inicio = db.Column(db.Date, nullable=True)
    data_fim = db.Column(db.Date, nullable=True)

    # Campo novo: duração estimada em horas.
    duracao_estimada_horas = db.Column(db.Integer, nullable=True)

    # Campo antigo mantido temporariamente para compatibilidade.
    duracao_estimada_dias = db.Column(db.Integer, nullable=True)

    prioridade = db.Column(db.String(10), nullable=False, default="média")
    status = db.Column(db.String(15), nullable=False, default="pendente")

    # Agora o tempo em minutos é opcional.
    duracao_estimada_minutos = db.Column(db.Integer, nullable=True)

    data_conclusao = db.Column(db.DateTime)

    sugestoes = db.relationship(
        "SugestaoReorganizacao", backref="tarefa", cascade="all, delete-orphan"
    )

    __table_args__ = (
        CheckConstraint(
            "prioridade IN ('baixa','média','alta')",
            name="ck_tarefa_prioridade",
        ),
        CheckConstraint(
            "status IN ('pendente','concluída')",
            name="ck_tarefa_status",
        ),
        CheckConstraint(
            "duracao_estimada_minutos IS NULL OR duracao_estimada_minutos > 0",
            name="ck_tarefa_duracao",
        ),
        CheckConstraint(
            "duracao_estimada_horas IS NULL OR duracao_estimada_horas > 0",
            name="ck_tarefa_duracao_horas",
        ),
    )


class Disponibilidade(db.Model):
    __tablename__ = "disponibilidade"

    id_disponibilidade = db.Column(db.Integer, primary_key=True)
    id_usuario = db.Column(
        db.Integer, db.ForeignKey("usuario.id_usuario"), nullable=False, index=True
    )
    dia_semana = db.Column(db.Integer, nullable=False)
    hora_inicio = db.Column(db.Time, nullable=False)
    hora_fim = db.Column(db.Time, nullable=False)

    __table_args__ = (
        CheckConstraint("dia_semana BETWEEN 1 AND 7", name="ck_disponibilidade_dia"),
    )


class PausaDisponibilidade(db.Model):
    __tablename__ = "pausa_disponibilidade"

    id_pausa = db.Column(db.Integer, primary_key=True)
    id_usuario = db.Column(
        db.Integer, db.ForeignKey("usuario.id_usuario"), nullable=False, index=True
    )
    dia_semana = db.Column(db.Integer, nullable=False)
    hora_inicio = db.Column(db.Time, nullable=False)
    hora_fim = db.Column(db.Time, nullable=False)

    __table_args__ = (
        CheckConstraint("dia_semana BETWEEN 1 AND 7", name="ck_pausa_dia"),
    )


class SugestaoReorganizacao(db.Model):
    __tablename__ = "sugestao_reorganizacao"

    id_sugestao = db.Column(db.Integer, primary_key=True)
    id_usuario = db.Column(
        db.Integer, db.ForeignKey("usuario.id_usuario"), nullable=False, index=True
    )
    id_tarefa = db.Column(
        db.Integer, db.ForeignKey("tarefa.id_tarefa"), nullable=False
    )
    motivo = db.Column(db.String(255), nullable=False)
    acao_sugerida = db.Column(db.String(30), nullable=False)
    data_geracao = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    aceita = db.Column(db.Boolean, nullable=False, default=False)


@login_manager.user_loader
def load_user(user_id):
    try:
        return db.session.get(Usuario, int(user_id))
    except (TypeError, ValueError):
        return None


def tarefa_do_usuario(task_id):
    return Tarefa.query.filter_by(
        id_tarefa=task_id,
        id_usuario=current_user.id_usuario
    ).first_or_404()


def converter_dias_semana(dias_recebidos):
    nomes_dias = {
        "segunda-feira": 1,
        "terça-feira": 2,
        "terca-feira": 2,
        "quarta-feira": 3,
        "quinta-feira": 4,
        "sexta-feira": 5,
        "sábado": 6,
        "sabado": 6,
        "domingo": 7,
    }

    resultado = set()

    for dia_raw in dias_recebidos:
        dia_raw = dia_raw.strip().lower()

        if dia_raw.isdigit():
            dia = int(dia_raw)
        else:
            dia = nomes_dias.get(dia_raw, 0)

        if 1 <= dia <= 7:
            resultado.add(dia)

    return sorted(resultado)


def minutos_entre(inicio, fim):
    inicio_minutos = inicio.hour * 60 + inicio.minute
    fim_minutos = fim.hour * 60 + fim.minute
    return max(0, fim_minutos - inicio_minutos)


def minutos_disponiveis_por_dia(disponibilidades, pausas):
    """
    Calcula os minutos disponíveis em cada dia,
    descontando pausas sem duplicar intervalos sobrepostos.
    """
    resultado = {dia: 0 for dia in range(1, 8)}

    for disponibilidade in disponibilidades:
        inicio = minutos_entre(time(0, 0), disponibilidade.hora_inicio)
        fim = minutos_entre(time(0, 0), disponibilidade.hora_fim)

        if fim <= inicio:
            continue

        intervalos_pausa = []

        for pausa in pausas:
            if pausa.dia_semana != disponibilidade.dia_semana:
                continue

            pausa_inicio = minutos_entre(time(0, 0), pausa.hora_inicio)
            pausa_fim = minutos_entre(time(0, 0), pausa.hora_fim)

            sobreposicao_inicio = max(inicio, pausa_inicio)
            sobreposicao_fim = min(fim, pausa_fim)

            if sobreposicao_fim > sobreposicao_inicio:
                intervalos_pausa.append(
                    (sobreposicao_inicio, sobreposicao_fim)
                )

        intervalos_pausa.sort()

        minutos_pausa = 0
        inicio_intervalo = None
        fim_intervalo = None

        for pausa_inicio, pausa_fim in intervalos_pausa:
            if inicio_intervalo is None:
                inicio_intervalo = pausa_inicio
                fim_intervalo = pausa_fim
            elif pausa_inicio <= fim_intervalo:
                fim_intervalo = max(fim_intervalo, pausa_fim)
            else:
                minutos_pausa += fim_intervalo - inicio_intervalo
                inicio_intervalo = pausa_inicio
                fim_intervalo = pausa_fim

        if inicio_intervalo is not None:
            minutos_pausa += fim_intervalo - inicio_intervalo

        resultado[disponibilidade.dia_semana] += max(
            0, (fim - inicio) - minutos_pausa
        )

    return resultado


@app.route("/")
def index():
    if current_user.is_authenticated:
        return redirect(url_for("tarefas"))
    return render_template("index.html")


@app.route("/cadastro", methods=["GET", "POST"])
def cadastro():
    if request.method == "POST":
        nome = request.form.get("nome", "").strip()
        email = request.form.get("email", "").strip().lower()
        senha = request.form.get("senha", "")

        if not nome or not email or len(senha) < 8:
            flash(
                "Preencha os campos. A senha deve ter pelo menos 8 caracteres.",
                "error",
            )
        elif Usuario.query.filter_by(email=email).first():
            flash("Este e-mail já está cadastrado.", "error")
        else:
            usuario = Usuario(
                nome=nome,
                email=email,
                senha_hash=generate_password_hash(senha),
            )
            db.session.add(usuario)
            db.session.commit()
            login_user(usuario)
            flash("Conta criada! Bem-vinda ao Tempo em Foco.", "success")
            return redirect(url_for("tarefas"))

    return render_template("cadastro.html")


@app.route("/entrar", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        senha = request.form.get("senha", "")
        usuario = Usuario.query.filter_by(email=email).first()

        if usuario and check_password_hash(usuario.senha_hash, senha):
            login_user(usuario)
            return redirect(url_for("tarefas"))

        flash("E-mail ou senha incorretos.", "error")

    return render_template("index.html")


@app.route("/sair")
@login_required
def sair():
    logout_user()
    return redirect(url_for("index"))


@app.route("/tarefas", methods=["GET", "POST"])
@login_required
def tarefas():
    if request.method == "POST":
        titulo = request.form.get("titulo", "").strip()
        descricao = request.form.get("descricao", "").strip()
        prioridade = request.form.get("prioridade", "média").strip().lower()
        prazo_str = request.form.get("prazo", "").strip()

        # Os dois campos de duração são opcionais.
        duracao_str = request.form.get("duracao", "").strip()
        duracao_horas_str = request.form.get("duracao_horas", "").strip()

        data_inicio_str = request.form.get("data_inicio", "").strip()
        data_fim_str = request.form.get("data_fim", "").strip()

        try:
            if not prazo_str:
                raise ValueError

            if "T" in prazo_str:
                prazo = datetime.strptime(prazo_str, "%Y-%m-%dT%H:%M")
            else:
                prazo = datetime.strptime(prazo_str, "%Y-%m-%d")

            duracao = int(duracao_str) if duracao_str else None
            duracao_horas = (
                int(duracao_horas_str) if duracao_horas_str else None
            )

            data_inicio = (
                datetime.strptime(data_inicio_str, "%Y-%m-%d").date()
                if data_inicio_str else None
            )
            data_fim = (
                datetime.strptime(data_fim_str, "%Y-%m-%d").date()
                if data_fim_str else None
            )

            if (
                not titulo
                or prioridade not in ("baixa", "média", "alta")
                or (duracao is not None and duracao <= 0)
                or (duracao_horas is not None and duracao_horas <= 0)
                or (data_inicio and data_fim and data_fim < data_inicio)
                or (data_inicio and data_fim and prazo.date() < data_fim)
            ):
                raise ValueError

            nova_tarefa = Tarefa(
                id_usuario=current_user.id_usuario,
                titulo=titulo,
                descricao=descricao or None,
                prazo=prazo,
                data_inicio=data_inicio,
                data_fim=data_fim,
                duracao_estimada_horas=duracao_horas,
                prioridade=prioridade,
                duracao_estimada_minutos=duracao,
            )

            db.session.add(nova_tarefa)
            db.session.commit()

            flash("Tarefa cadastrada.", "success")
            return redirect(url_for("tarefas"))

        except (ValueError, TypeError):
            db.session.rollback()
            flash(
                "Confira os campos: datas válidas, horas e minutos maiores "
                "que zero quando preenchidos e prazo compatível com o período.",
                "error",
            )

    lista_tarefas = Tarefa.query.filter_by(
        id_usuario=current_user.id_usuario
    ).order_by(Tarefa.status.asc(), Tarefa.prazo.asc()).all()

    disponibilidades = Disponibilidade.query.filter_by(
        id_usuario=current_user.id_usuario
    ).order_by(
        Disponibilidade.dia_semana,
        Disponibilidade.hora_inicio
    ).all()

    pausas = PausaDisponibilidade.query.filter_by(
        id_usuario=current_user.id_usuario
    ).order_by(
        PausaDisponibilidade.dia_semana,
        PausaDisponibilidade.hora_inicio
    ).all()

    return render_template(
        "tarefas.html",
        tarefas=lista_tarefas,
        disponibilidades=disponibilidades,
        pausas=pausas,
    )


@app.route("/tarefa/<int:task_id>/concluir", methods=["POST"])
@login_required
def concluir_tarefa(task_id):
    tarefa = tarefa_do_usuario(task_id)
    tarefa.status = "concluída"
    tarefa.data_conclusao = datetime.utcnow()
    db.session.commit()
    flash("Tarefa marcada como concluída.", "success")
    return redirect(url_for("tarefas"))


@app.route("/tarefa/<int:task_id>/excluir", methods=["POST"])
@login_required
def excluir_tarefa(task_id):
    tarefa = tarefa_do_usuario(task_id)
    db.session.delete(tarefa)
    db.session.commit()
    flash("Tarefa excluída.", "success")
    return redirect(url_for("tarefas"))


@app.route("/disponibilidade", methods=["POST"])
@login_required
def adicionar_disponibilidade():
    try:
        dias_recebidos = request.form.getlist("dias")

        if not dias_recebidos:
            dia_antigo = request.form.get("dia", "").strip()
            if dia_antigo:
                dias_recebidos = [dia_antigo]

        dias = converter_dias_semana(dias_recebidos)
        inicio = time.fromisoformat(request.form.get("inicio", ""))
        fim = time.fromisoformat(request.form.get("fim", ""))

        if not dias or fim <= inicio:
            raise ValueError

        conflitos = []

        for dia in dias:
            existentes = Disponibilidade.query.filter_by(
                id_usuario=current_user.id_usuario,
                dia_semana=dia,
            ).all()

            if any(
                inicio < item.hora_fim and fim > item.hora_inicio
                for item in existentes
            ):
                conflitos.append(dia)

        if conflitos:
            flash(
                "Há sobreposição com outro período em pelo menos um dos dias "
                "selecionados. Nenhum período foi adicionado.",
                "error",
            )
        else:
            for dia in dias:
                db.session.add(
                    Disponibilidade(
                        id_usuario=current_user.id_usuario,
                        dia_semana=dia,
                        hora_inicio=inicio,
                        hora_fim=fim,
                    )
                )

            db.session.commit()
            flash(
                "Disponibilidade adicionada para os dias selecionados.",
                "success",
            )

    except ValueError:
        db.session.rollback()
        flash("Informe dias e um intervalo de horários válido.", "error")

    return redirect(url_for("tarefas"))


@app.route("/disponibilidade/<int:availability_id>/excluir", methods=["POST"])
@login_required
def excluir_disponibilidade(availability_id):
    item = Disponibilidade.query.filter_by(
        id_disponibilidade=availability_id,
        id_usuario=current_user.id_usuario,
    ).first_or_404()

    db.session.delete(item)
    db.session.commit()
    flash("Período removido.", "success")
    return redirect(url_for("tarefas"))


@app.route("/pausa", methods=["POST"])
@login_required
def adicionar_pausa():
    try:
        dias_recebidos = request.form.getlist("dias")

        if not dias_recebidos:
            dia_antigo = request.form.get("dia", "").strip()
            if dia_antigo:
                dias_recebidos = [dia_antigo]

        dias = converter_dias_semana(dias_recebidos)
        inicio = time.fromisoformat(request.form.get("inicio", ""))
        fim = time.fromisoformat(request.form.get("fim", ""))

        if not dias or fim <= inicio:
            raise ValueError

        for dia in dias:
            db.session.add(
                PausaDisponibilidade(
                    id_usuario=current_user.id_usuario,
                    dia_semana=dia,
                    hora_inicio=inicio,
                    hora_fim=fim,
                )
            )

        db.session.commit()
        flash("Pausa cadastrada para os dias selecionados.", "success")

    except ValueError:
        db.session.rollback()
        flash("Informe dias e um intervalo de pausa válido.", "error")

    return redirect(url_for("tarefas"))


@app.route("/pausa/<int:pause_id>/excluir", methods=["POST"])
@login_required
def excluir_pausa(pause_id):
    pausa = PausaDisponibilidade.query.filter_by(
        id_pausa=pause_id,
        id_usuario=current_user.id_usuario,
    ).first_or_404()

    db.session.delete(pausa)
    db.session.commit()
    flash("Pausa removida.", "success")
    return redirect(url_for("tarefas"))


@app.route("/sugestoes")
@app.route("/planejamento")
@login_required
def planejamento():
    pendentes = Tarefa.query.filter_by(
        id_usuario=current_user.id_usuario,
        status="pendente",
    ).order_by(Tarefa.prazo.asc()).all()

    disponibilidades = Disponibilidade.query.filter_by(
        id_usuario=current_user.id_usuario
    ).all()

    pausas = PausaDisponibilidade.query.filter_by(
        id_usuario=current_user.id_usuario
    ).all()

    minutos_por_dia = minutos_disponiveis_por_dia(
        disponibilidades,
        pausas
    )
    total_minutos = sum(minutos_por_dia.values())

    tarefas_minutos = sum(
        tarefa.duracao_estimada_minutos or 0
        for tarefa in pendentes
    )

    prioridades_altas = sum(
        1 for tarefa in pendentes if tarefa.prioridade == "alta"
    )

    sugestoes = []

    ordenadas = sorted(
        pendentes,
        key=lambda tarefa: (
            {"alta": 0, "média": 1, "baixa": 2}.get(
                tarefa.prioridade, 3
            ),
            tarefa.prazo,
        ),
    )

    for tarefa in ordenadas:
        if tarefa.prazo.date() < date.today():
            motivo = (
                "O prazo desta tarefa já passou. Revise e atualize a data."
            )
            acao = "revisar prazo"

        elif tarefa.prioridade == "alta":
            motivo = (
                "Esta tarefa tem prioridade alta. Considere reservá-la primeiro."
            )
            acao = "priorizar tarefa"

        elif tarefa.data_inicio and tarefa.data_inicio > date.today():
            motivo = (
                "A tarefa começa em uma data futura. Organize as outras "
                "atividades até lá."
            )
            acao = "organizar tarefa"

        else:
            motivo = (
                "Organize esta tarefa conforme o prazo e o tempo disponível."
            )
            acao = "organizar tarefa"

        sugestoes.append({
            "id_tarefa": tarefa.id_tarefa,
            "titulo": tarefa.titulo,
            "prazo": tarefa.prazo,
            "prioridade": tarefa.prioridade,
            "duracao": tarefa.duracao_estimada_minutos,
            "duracao_horas": tarefa.duracao_estimada_horas,
            "data_inicio": tarefa.data_inicio,
            "data_fim": tarefa.data_fim,
            "motivo": motivo,
            "acao": acao,
        })

    return render_template(
        "sugestoes.html",
        tarefas=pendentes,
        total_minutos=total_minutos,
        minutos_por_dia=minutos_por_dia,
        tarefas_minutos=tarefas_minutos,
        prioridades_altas=prioridades_altas,
        sugestoes=sugestoes,
    )


@app.route("/sugestao/<int:suggestion_id>/aceitar", methods=["POST"])
@login_required
def aceitar_sugestao(suggestion_id):
    sugestao = SugestaoReorganizacao.query.filter_by(
        id_sugestao=suggestion_id,
        id_usuario=current_user.id_usuario,
    ).first_or_404()

    sugestao.aceita = True
    db.session.commit()

    flash(
        "Sugestão aceita. Ajuste a tarefa conforme a recomendação; "
        "nenhuma alteração automática foi feita.",
        "success",
    )
    return redirect(url_for("planejamento"))


@app.cli.command("init-db")
def init_db():
    """Cria tabelas novas. Não altera tabelas existentes."""
    db.create_all()
    print("Tabelas criadas.")


if __name__ == "__main__":
    with app.app_context():
        db.create_all()

    app.run(debug=os.getenv("FLASK_DEBUG", "true").lower() == "true")