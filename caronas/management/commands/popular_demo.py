import random
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from avaliacoes.models import Avaliacao
from caronas.models import Carona, Reserva
from contas.models import Perfil
from denuncias.models import DecisaoModeracao, Denuncia
from notificacoes.models import Notificacao

PREFIXO = 'demo.'
MARCA = '[demo]'  # marca as caronas do usuário real criadas aqui, para o --limpar achá-las
SENHA_PADRAO = 'demo1234'

PESSOAS = [
    ('Ana', 'Souza', 'Tecnologia em Análise e Desenvolvimento de Sistemas', 'CNAT'),
    ('Bruno', 'Lima', 'Engenharia de Energias', 'CNAT'),
    ('Carla', 'Mendes', 'Técnico em Informática', 'ZN'),
    ('Diego', 'Rocha', 'Licenciatura em Física', 'CNAT'),
    ('Elisa', 'Freitas', 'Técnico em Edificações', 'PAR'),
    ('Felipe', 'Costa', 'Gestão Pública', 'CAL'),
    ('Gabriela', 'Nunes', 'Técnico em Eletrotécnica', 'CNAT'),
    ('Henrique', 'Alves', 'Redes de Computadores', 'CNAT'),
    ('Isabela', 'Pereira', 'Técnico em Administração', 'ZN'),
    ('João', 'Batista', 'Engenharia Civil', 'CNAT'),
    ('Larissa', 'Medeiros', 'Licenciatura em Química', 'PAR'),
    ('Marcos', 'Dantas', 'Técnico em Mecânica', 'CNAT'),
    ('Natália', 'Fernandes', 'Gestão de Turismo', 'CAL'),
    ('Otávio', 'Bezerra', 'Tecnologia em Sistemas para Internet', 'CNAT'),
]

TRAJETOS = [
    ('Ponta Negra', 'IFRN Campus Natal-Central', 'Posto da Av. Roberto Freire'),
    ('Parnamirim', 'IFRN Campus Natal-Central', 'Rodoviária de Parnamirim'),
    ('IFRN Campus Natal-Central', 'Zona Norte', 'Portão principal do campus'),
    ('Zona Norte', 'IFRN Campus Natal-Zona Norte', 'Shopping Via Direta'),
    ('Nova Parnamirim', 'IFRN Campus Parnamirim', 'Praça do Nova Parnamirim'),
    ('Lagoa Nova', 'IFRN Campus Natal-Cidade Alta', 'Midway Mall'),
    ('Capim Macio', 'IFRN Campus Natal-Central', 'Natal Shopping'),
    ('IFRN Campus Natal-Central', 'Ponta Negra', 'Estacionamento do bloco de ensino'),
    ('São Gonçalo do Amarante', 'IFRN Campus Natal-Zona Norte', 'Praça central de São Gonçalo'),
    ('Macaíba', 'IFRN Campus Natal-Central', 'Posto na entrada de Macaíba'),
    ('Alecrim', 'IFRN Campus Natal-Central', 'Parada da Av. Presidente Bandeira'),
    ('IFRN Campus Parnamirim', 'Parnamirim', 'Guarita do campus'),
]

OBSERVACOES = [
    '', '', 'Ar-condicionado ligado, pode trazer mochila grande.',
    'Saio pontualmente, não consigo esperar.', 'Aceito dividir a gasolina.',
    'Carro prata, placa final 42.', 'Passo pela BR-101.',
]

COMENTARIOS_DENUNCIA = [
    'Não apareceu no ponto de encontro e não avisou.',
    'Dirigiu acima da velocidade o trajeto todo.',
    'O ponto de encontro informado não existe.',
    'Foi grosseiro com os passageiros.',
]


class Command(BaseCommand):
    help = ('Cria estudantes, caronas, reservas, avaliações, notificações e denúncias '
            'fictícios para testes locais. Os estudantes fictícios entram com a matrícula '
            f'"{PREFIXO}<nome>" e a senha "{SENHA_PADRAO}".')

    def add_arguments(self, parser):
        parser.add_argument(
            '--para', metavar='MATRICULA', action='append', default=None,
            help='Envolve esse usuário real nos dados (motorista, passageiro, avaliado, '
                 'notificado). Pode repetir. Padrão: todo usuário real com perfil.')
        parser.add_argument('--limpar', action='store_true',
                            help='Apaga os dados de demonstração antes de criar de novo.')
        parser.add_argument('--senha', default=SENHA_PADRAO,
                            help='Senha dos estudantes fictícios.')
        parser.add_argument('--semente', type=int, default=42,
                            help='Semente aleatória, para gerar sempre os mesmos dados.')

    @transaction.atomic
    def handle(self, *args, **options):
        User = get_user_model()
        self.rng = random.Random(options['semente'])

        reais = User.objects.filter(perfil__isnull=False).exclude(username__startswith=PREFIXO)
        if options['para']:
            reais = User.objects.filter(username__in=options['para'])
            faltando = set(options['para']) - set(reais.values_list('username', flat=True))
            if faltando:
                raise CommandError(f'Usuário(s) não encontrado(s): {", ".join(sorted(faltando))}')
        reais = list(reais)

        if options['limpar']:
            self._limpar(reais)
        elif User.objects.filter(username__startswith=PREFIXO).exists():
            self.stdout.write('Dados de demonstração já existem. Use --limpar para recriar.')
            return

        self.agora = timezone.localtime()
        self.hoje = self.agora.replace(minute=0, second=0, microsecond=0)

        demos = self._criar_pessoas(options['senha'])
        self._caronas_entre_demos(demos)
        for real in reais:
            self._caronas_com(real, demos)
        self._denuncias(demos)

        self.stdout.write(self.style.SUCCESS(
            f'{len(demos)} estudantes fictícios, {Carona.objects.count()} caronas, '
            f'{Reserva.objects.count()} reservas, {Avaliacao.objects.count()} avaliações, '
            f'{Notificacao.objects.count()} notificações e {Denuncia.objects.count()} denúncias '
            'no banco.'))
        if reais:
            self.stdout.write('Dados ligados a: ' + ', '.join(u.username for u in reais))
        self.stdout.write(f'Entre como qualquer fictício com "{demos[0].username}" / '
                          f'"{options["senha"]}".')

    # ------------------------------------------------------------------ limpeza

    def _limpar(self, reais):
        User = get_user_model()
        demos = User.objects.filter(username__startswith=PREFIXO)
        caronas_reais = Carona.objects.filter(motorista__in=reais, observacoes__startswith=MARCA)
        alvo = (Denuncia.objects.filter(denunciante__in=demos)
                | Denuncia.objects.filter(usuario__in=demos)
                | Denuncia.objects.filter(carona__motorista__in=demos)
                | Denuncia.objects.filter(carona__in=caronas_reais)
                | Denuncia.objects.filter(avaliacao__avaliador__in=demos)
                | Denuncia.objects.filter(avaliacao__avaliado__in=demos))
        DecisaoModeracao.objects.filter(denuncia__in=alvo).delete()
        Denuncia.objects.filter(pk__in=alvo.values('pk')).delete()
        caronas_reais.delete()
        Notificacao.objects.filter(destinatario__in=reais, mensagem__startswith=MARCA).delete()
        n = demos.count()
        demos.delete()
        self.stdout.write(f'Removidos {n} estudantes fictícios e seus dados.')

    # ------------------------------------------------------------------ pessoas

    def _criar_pessoas(self, senha):
        User = get_user_model()
        demos = []
        for i, (nome, sobrenome, curso, campus) in enumerate(PESSOAS, start=1):
            username = f'{PREFIXO}{nome.lower().replace("ã", "a").replace("á", "a").replace("ó", "o")}'
            user = User(username=username, first_name=nome, last_name=sobrenome,
                        email=f'{username}@exemplo.com')
            user.set_password(senha)
            user.save()
            Perfil.objects.create(usuario=user, matricula=f'DEMO{i:04d}', curso=curso, campus=campus)
            demos.append(user)
        return demos

    # ------------------------------------------------------------------ helpers

    def _quando(self, dias, hora):
        return (self.hoje + timedelta(days=dias)).replace(hour=hora)

    def _carona(self, motorista, dias, hora, vagas, status=Carona.Status.PUBLICADA,
                trajeto=None, marca=False, **extra):
        origem, destino, encontro = trajeto or self.rng.choice(TRAJETOS)
        obs = self.rng.choice(OBSERVACOES)
        if marca:
            obs = f'{MARCA} {obs}'.strip()
        return Carona.objects.create(
            motorista=motorista, origem=origem, destino=destino, ponto_encontro=encontro,
            data_hora=self._quando(dias, hora), vagas=vagas, status=status,
            observacoes=obs, **extra)

    def _reserva(self, carona, passageiro, status=Reserva.Status.ACEITA):
        return Reserva.objects.create(carona=carona, passageiro=passageiro, status=status)

    def _avaliar(self, carona, avaliador, avaliado, nota=None):
        nota = nota or self.rng.choices([5, 4, 3, 2, 1], weights=[50, 30, 10, 6, 4])[0]
        return Avaliacao.objects.create(carona=carona, avaliador=avaliador,
                                        avaliado=avaliado, nota=nota)

    def _avisar(self, destinatario, tipo, mensagem, carona=None, lida=False, real=False):
        if real:
            mensagem = f'{MARCA} {mensagem}'
        return Notificacao.objects.create(destinatario=destinatario, tipo=tipo,
                                          mensagem=mensagem[:255], carona=carona, lida=lida)

    def _concluida(self, motorista, passageiros, dias_atras, marca=False, avaliar_todos=True):
        carona = self._carona(motorista, -dias_atras, self.rng.choice([6, 7, 12, 17, 18]),
                              len(passageiros) + self.rng.randint(0, 1),
                              status=Carona.Status.CONCLUIDA, marca=marca)
        for p in passageiros:
            self._reserva(carona, p)
            if avaliar_todos or self.rng.random() < 0.7:
                self._avaliar(carona, p, motorista)
                self._avaliar(carona, motorista, p)
        return carona

    # ------------------------------------------------------------------ cenários

    def _caronas_entre_demos(self, demos):
        rng = self.rng
        motoristas = demos[:9]

        # Histórico: várias caronas concluídas para dar reputação e contagens.
        for dias_atras in range(1, 40, 2):
            motorista = rng.choice(motoristas)
            outros = [d for d in demos if d != motorista]
            self._concluida(motorista, rng.sample(outros, rng.randint(1, 3)), dias_atras,
                            avaliar_todos=False)

        # Algumas canceladas no passado e reservas canceladas pelos passageiros.
        for dias_atras in (2, 9, 15):
            m = rng.choice(motoristas)
            c = self._carona(m, -dias_atras, 7, 3, status=Carona.Status.CANCELADA,
                             motivo_cancelamento='Carro na oficina.')
            self._reserva(c, rng.choice([d for d in demos if d != m]), Reserva.Status.CANCELADA)

        # Próximos dias: disponíveis, lotadas e com pedidos pendentes/recusados.
        for dias in range(0, 8):
            for _ in range(rng.randint(1, 3)):
                m = rng.choice(motoristas)
                hora = rng.choice([6, 7, 12, 13, 17, 18, 21])
                if dias == 0 and hora <= self.agora.hour + 1:
                    hora = min(self.agora.hour + 2, 23)
                vagas = rng.randint(1, 4)
                c = self._carona(m, dias, hora, vagas)
                outros = rng.sample([d for d in demos if d != m], k=vagas + 1)
                for p in outros[:rng.randint(0, vagas)]:
                    self._reserva(c, p)
                if rng.random() < 0.4:
                    self._reserva(c, outros[-1], Reserva.Status.PENDENTE)
                if rng.random() < 0.2:
                    self._reserva(c, outros[-1], Reserva.Status.RECUSADA)
                c.atualizar_lotacao()

    def _caronas_com(self, eu, demos):
        rng = self.rng
        D = Notificacao.Tipo
        R = Reserva.Status

        # --- Como motorista -------------------------------------------------
        # Concluídas, já avaliadas: alimentam a reputação e o perfil.
        for dias_atras in (3, 6, 10, 14, 21):
            self._concluida(eu, rng.sample(demos, rng.randint(1, 3)), dias_atras, marca=True)
        # Concluída recente sem avaliações, para testar a tela de avaliar.
        sem_nota = self._carona(eu, -1, 18, 2, status=Carona.Status.CONCLUIDA, marca=True)
        for p in demos[9:11]:
            self._reserva(sem_nota, p)

        # Amanhã: com pedidos pendentes para aceitar/recusar.
        pedidos = self._carona(eu, 1, 7, 3, marca=True,
                               trajeto=('Ponta Negra', 'IFRN Campus Natal-Central',
                                        'Posto da Av. Roberto Freire'))
        self._reserva(pedidos, demos[0])
        for p in demos[1:4]:
            self._reserva(pedidos, p, R.PENDENTE)
            self._avisar(eu, D.SOLICITACAO,
                         f'{p.get_full_name()} pediu uma vaga na sua carona para '
                         f'{pedidos.destino}.', pedidos, real=True)
        self._reserva(pedidos, demos[4], R.RECUSADA)
        pedidos.atualizar_lotacao()

        # Daqui a 3 dias: lotada.
        lotada = self._carona(eu, 3, 17, 2, marca=True)
        for p in demos[5:7]:
            self._reserva(lotada, p)
        lotada.atualizar_lotacao()

        # Daqui a 5 dias: vazia, para editar/cancelar à vontade.
        self._carona(eu, 5, 12, 4, marca=True)

        # Em 20 minutos: já pode ser iniciada.
        iniciar = self._carona(eu, 0, 0, 2, marca=True)
        iniciar.data_hora = self.agora + timedelta(minutes=20)
        iniciar.save(update_fields=['data_hora'])
        self._reserva(iniciar, demos[7])
        self._avisar(eu, D.LEMBRETE, 'Sua carona sai em breve. Confira o ponto de encontro.',
                     iniciar, real=True)

        # Cancelada por mim.
        self._carona(eu, -4, 7, 3, status=Carona.Status.CANCELADA, marca=True,
                     motivo_cancelamento='Imprevisto em casa.')

        # --- Como passageiro --------------------------------------------------
        def carona_de(motorista, dias, hora, vagas=3, **kw):
            return self._carona(motorista, dias, hora, vagas, **kw)

        # Concluídas em que fui passageiro (avaliei e fui avaliado).
        for i, dias_atras in enumerate((2, 5, 8, 12, 18, 25)):
            m = demos[i]
            c = carona_de(m, -dias_atras, 7, status=Carona.Status.CONCLUIDA)
            self._reserva(c, eu)
            self._avaliar(c, eu, m)
            self._avaliar(c, m, eu, nota=rng.choice([4, 5, 5]))
        # Concluída que ainda não avaliei.
        c = carona_de(demos[8], -1, 7, status=Carona.Status.CONCLUIDA)
        self._reserva(c, eu)

        # Futuras: confirmada, pendente, recusada e cancelada por mim.
        confirmada = carona_de(demos[2], 2, 6)
        self._reserva(confirmada, eu)
        self._avisar(eu, D.DECISAO, f'{demos[2].first_name} aceitou seu pedido de vaga.',
                     confirmada, real=True)

        pendente = carona_de(demos[3], 2, 17)
        self._reserva(pendente, eu, R.PENDENTE)

        recusada = carona_de(demos[4], 4, 7)
        self._reserva(recusada, eu, R.RECUSADA)
        self._avisar(eu, D.DECISAO, f'{demos[4].first_name} recusou seu pedido de vaga.',
                     recusada, lida=True, real=True)

        desisti = carona_de(demos[5], 3, 12)
        self._reserva(desisti, eu, R.CANCELADA)

        alterada = carona_de(demos[6], 6, 13)
        self._reserva(alterada, eu)
        self._avisar(eu, D.ALTERACAO,
                     f'{demos[6].first_name} mudou o horário da carona para '
                     f'{alterada.data_hora:%d/%m às %H:%M}.', alterada, real=True)

        cancelada = carona_de(demos[7], 1, 18, status=Carona.Status.CANCELADA,
                              motivo_cancelamento='Pneu furado.')
        self._reserva(cancelada, eu, R.CANCELADA)
        self._avisar(eu, D.CANCELAMENTO,
                     f'{demos[7].first_name} cancelou a carona: Pneu furado.', cancelada,
                     real=True)

        # Em andamento agora, comigo de passageiro.
        andamento = carona_de(demos[1], 0, 0, status=Carona.Status.EM_ANDAMENTO)
        andamento.data_hora = self.agora - timedelta(minutes=15)
        andamento.save(update_fields=['data_hora'])
        self._reserva(andamento, eu)

        # Uma denúncia minha sobre um fictício.
        Denuncia.objects.create(denunciante=eu, usuario=demos[12],
                                motivo=Denuncia.Motivo.AUSENCIA,
                                descricao='Pediu vaga, foi aceito e não apareceu.')

    def _denuncias(self, demos):
        rng = self.rng
        admin = get_user_model().objects.filter(is_superuser=True).first()
        for i in range(4):
            denunciante, alvo = rng.sample(demos, 2)
            d = Denuncia.objects.create(
                denunciante=denunciante, usuario=alvo,
                motivo=rng.choice(Denuncia.Motivo.values),
                descricao=COMENTARIOS_DENUNCIA[i],
                status=Denuncia.Status.PENDENTE if i < 2 or not admin else Denuncia.Status.IMPROCEDENTE)
            if d.status != Denuncia.Status.PENDENTE:
                DecisaoModeracao.objects.create(
                    denuncia=d, administrador=admin, resultado=d.status,
                    justificativa='Sem evidências suficientes.')
        carona = Carona.objects.filter(motorista__in=demos, status=Carona.Status.CONCLUIDA).first()
        Denuncia.objects.create(denunciante=carona.reservas.first().passageiro, carona=carona,
                                motivo=Denuncia.Motivo.INFORMACAO_FALSA,
                                descricao='O horário real de saída foi 40 minutos depois.')
        avaliacao = Avaliacao.objects.filter(avaliado__in=demos, nota__lte=2).first()
        if avaliacao:
            Denuncia.objects.create(denunciante=avaliacao.avaliado, avaliacao=avaliacao,
                                    motivo=Denuncia.Motivo.CONDUTA,
                                    descricao='Nota injusta, a carona correu bem.')
