from app.schemas import ConviteOrientacaoCreate, ConviteOrientacaoPublic

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy.orm import selectinload
from app import schemas, crud, models, auth
from app.database import get_db
from typing import List
import os
import uuid
from pathlib import Path
from datetime import datetime

router = APIRouter(prefix="/students", tags=["Students"])

UPLOAD_DIR = Path("uploads/tarefa_files")  # Unificando diretório
ALLOWED_FILE_TYPES = ["application/pdf", "application/vnd.openxmlformats-officedocument.wordprocessingml.document", 
                     "application/msword", "text/plain", "image/jpeg", "image/png", "image/gif"]
MAX_FILE_SIZE_MB = 20
MAX_FILE_SIZE_BYTES = MAX_FILE_SIZE_MB * 1024 * 1024

@router.get("/me", response_model=schemas.EstudantePublic)
async def read_student_me(
    current_user: models.Estudante = Depends(auth.get_current_active_user)
):
    if not isinstance(current_user, models.Estudante):
        raise HTTPException(status_code=403, detail="Not a student account")
    return current_user

@router.get("/me/meu-orientador")
async def get_meu_orientador(
    db: AsyncSession = Depends(get_db),
    current_student: models.Estudante = Depends(auth.get_current_active_user)
):
    """
    Retorna os dados do orientador do estudante, incluindo Google Agenda.
    """
    if not isinstance(current_student, models.Estudante):
        raise HTTPException(status_code=403, detail="Acesso permitido apenas para estudantes.")
    
    # Busca o TCC do estudante para encontrar o orientador
    tccs = await crud.get_tccs_by_estudante_id(db, current_student.id)
    if not tccs:
        raise HTTPException(status_code=404, detail="Você ainda não possui um orientador definido.")
    
    tcc = tccs[0]  # Primeiro (e único) TCC do estudante
    
    # Busca os dados completos do orientador
    orientador = await crud.get_professor_by_id(db, tcc.orientador_id)
    if not orientador:
        raise HTTPException(status_code=404, detail="Orientador não encontrado.")
    
    return {
        "id": orientador.id,
        "nome": orientador.nome,
        "email": orientador.email,
        "siape": orientador.siape,
        "departamento": orientador.departamento,
        "titulacao": orientador.titulacao,
        "telefone": orientador.telefone,
        "google_agenda_url": getattr(orientador, 'google_agenda_url', None),
        "tcc": {
            "id": tcc.id,
            "titulo": tcc.titulo,
            "descricao": tcc.descricao,
            "status": tcc.status.value if tcc.status else None
        }
    }

# NOVO: Endpoint para listar todos os professores para um aluno logado.
@router.get("/professors", response_model=List[schemas.ProfessorPublic])
async def list_all_professors_for_student(
    db: AsyncSession = Depends(get_db),
    current_student: models.Estudante = Depends(auth.get_current_active_user)
):
    """
    Lista todos os professores cadastrados no sistema.
    Acesso permitido para qualquer estudante autenticado.
    """
    if not isinstance(current_student, models.Estudante):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Acesso permitido apenas para estudantes.")
    
    professores = await crud.get_professores(db, skip=0, limit=1000) # Limite alto para buscar todos
    return professores

@router.get("/me/convites-orientacao", response_model=List[schemas.ConviteOrientacaoPublic])
async def get_meus_convites_recebidos(
    db: AsyncSession = Depends(get_db),
    current_student: models.Estudante = Depends(auth.get_current_active_user)
):
    """
    Lista todos os convites de orientação recebidos pelo estudante logado.
    """
    if not isinstance(current_student, models.Estudante):
        raise HTTPException(status_code=403, detail="Acesso permitido apenas para contas de estudante.")
    
    convites = await crud.get_convites_by_estudante_id(db, estudante_id=current_student.id)
    return convites

@router.post("/me/convites-orientacao/{convite_id}/responder", response_model=schemas.ConviteRespostaPublic)
async def responder_convite_orientacao(
    convite_id: int,
    resposta: schemas.ConviteOrientacaoUpdate,
    db: AsyncSession = Depends(get_db),
    current_student: models.Estudante = Depends(auth.get_current_active_user)
):
    """
    2. Aluno: Aceitar/Recusar convite de orientação.

    Permite que o estudante logado aceite ou recuse um convite pendente.
    Se o convite for aceito, um novo TCC é criado automaticamente e retornado na resposta.
    """
    if not isinstance(current_student, models.Estudante):
        raise HTTPException(status_code=403, detail="Acesso permitido apenas para contas de estudante.")

    convite = await crud.get_convite_by_id(db, convite_id)
    if not convite:
        raise HTTPException(status_code=404, detail="Convite não encontrado.")
    if convite.estudante_id != current_student.id:
        raise HTTPException(status_code=403, detail="Este convite não pertence a você.")
    if convite.status != models.StatusConvite.PENDENTE:
        raise HTTPException(status_code=400, detail=f"Este convite já foi respondido com o status '{convite.status.value}'.")
    if resposta.status not in [models.StatusConvite.ACEITO, models.StatusConvite.RECUSADO]:
        raise HTTPException(status_code=400, detail="A resposta deve ser 'aceito' ou 'recusado'.")

    novo_tcc = None

    if resposta.status == models.StatusConvite.ACEITO:
        existing_tcc = await crud.get_tccs_by_estudante_id(db, current_student.id)
        if existing_tcc:
            raise HTTPException(status_code=409, detail="Conflito: Você já possui um TCC registrado e não pode aceitar um novo convite.")

    # Atualiza o status do convite no banco de dados
    await crud.update_convite_orientacao(db, convite=convite, update_data=resposta)

    # Se foi aceito, cria o TCC
    if resposta.status == models.StatusConvite.ACEITO:
        tcc_in = schemas.TCCCreate(
            titulo=convite.titulo_proposto,
            descricao=convite.descricao_proposta,
            estudante_id=convite.estudante_id,
        )
        novo_tcc = await crud.create_tcc(db=db, tcc_in=tcc_in, orientador_id=convite.professor_id)

    # CORREÇÃO: Busca novamente o convite pelo ID para garantir que todos os relacionamentos
    # (professor, estudante) sejam carregados pelo `selectinload` presente em `crud.get_convite_by_id`.
    # Isso resolve o erro `MissingGreenlet`.
    convite_completo = await crud.get_convite_by_id(db, convite_id)

    return schemas.ConviteRespostaPublic(convite=convite_completo, tcc=novo_tcc)


@router.get("/me/tcc", response_model=schemas.TCCPublic)
async def get_my_current_tcc(
    db: AsyncSession = Depends(get_db),
    current_student: models.Estudante = Depends(auth.get_current_active_user)
):
    """Retorna o TCC atual do estudante (para uso no localStorage)"""
    if not isinstance(current_student, models.Estudante):
        raise HTTPException(status_code=403, detail="Acesso permitido apenas para contas de estudante.")
    
    tcc = await crud.get_tccs_by_estudante_id(db, estudante_id=current_student.id)
    if not tcc:
        raise HTTPException(status_code=404, detail="Você ainda não possui um TCC registrado.")
    
    return tcc[0]  # Retorna o primeiro TCC (deve ser único por estudante)

@router.get("/me/tccs", response_model=List[schemas.TCCPublic])
async def get_my_tccs(
    db: AsyncSession = Depends(get_db),
    current_student: models.Estudante = Depends(auth.get_current_active_user)
):
    if not isinstance(current_student, models.Estudante):
        raise HTTPException(status_code=403, detail="Acesso permitido apenas para contas de estudante.")
    
    tccs = await crud.get_tccs_by_estudante_id(db, estudante_id=current_student.id)
    return tccs

@router.post("/tccs/{tcc_id}/upload_file", response_model=schemas.TCCFilePublic, status_code=status.HTTP_201_CREATED)
async def upload_tcc_file(
    tcc_id: int,
    file: UploadFile = File(...),
    current_user: models.Estudante = Depends(auth.get_current_active_user),
    db: AsyncSession = Depends(get_db)
):
    if not isinstance(current_user, models.Estudante):
        raise HTTPException(status_code=403, detail="Apenas estudantes podem fazer upload de arquivos de TCC.")

    tcc = await crud.get_tcc_by_id(db, tcc_id)
    if not tcc:
        raise HTTPException(status_code=404, detail="TCC não encontrado.")
    
    if tcc.estudante_id != current_user.id:
        raise HTTPException(status_code=403, detail="Você só pode fazer upload de arquivos para seus próprios TCCs.")

    if file.content_type not in ALLOWED_FILE_TYPES:
        raise HTTPException(
            status_code=400,
            detail=f"Tipo de arquivo inválido. Tipos permitidos são: {', '.join([ft.split('/')[-1] for ft in ALLOWED_FILE_TYPES])}"
        )

    file.file.seek(0, os.SEEK_END)
    file_size = file.file.tell()
    file.file.seek(0)

    if file_size > MAX_FILE_SIZE_BYTES:
        raise HTTPException(
            status_code=400,
            detail=f"O tamanho do arquivo excede o limite de {MAX_FILE_SIZE_MB}MB."
        )
    
    unique_filename = f"{uuid.uuid4()}_{file.filename}"
    file_path = UPLOAD_DIR / unique_filename

    try:
        with open(file_path, "wb") as buffer:
            while True:
                chunk = await file.read(1024 * 1024)
                if not chunk:
                    break
                buffer.write(chunk)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Não foi possível salvar o arquivo: {e}")

    tcc_file_in_db = schemas.TCCFileCreate(
        tcc_id=tcc_id,
        filename=file.filename,
        filepath=f"uploads/tarefa_files/{unique_filename}",
        filetype=file.content_type,
    )
    db_tcc_file = await crud.create_tcc_file(db, tcc_file_in=tcc_file_in_db)

    return db_tcc_file

@router.get("/tccs/{tcc_id}/files", response_model=List[schemas.TCCFilePublic])
async def get_tcc_files(
    tcc_id: int,
    current_user: models.Estudante = Depends(auth.get_current_active_user),
    db: AsyncSession = Depends(get_db)
):
    if not isinstance(current_user, models.Estudante):
        raise HTTPException(status_code=403, detail="Não é uma conta de estudante.")

    tcc = await crud.get_tcc_by_id(db, tcc_id)
    if not tcc:
        raise HTTPException(status_code=404, detail="TCC não encontrado.")
    
    if tcc.estudante_id != current_user.id:
        raise HTTPException(status_code=403, detail="Você só pode visualizar arquivos para seus próprios TCCs.")

    files = await crud.get_tcc_files_by_tcc_id(db, tcc_id)
    return files

@router.post("/tarefas/{tarefa_id}/arquivos", response_model=schemas.ArquivoPublic, status_code=status.HTTP_201_CREATED)
async def upload_file_for_task(
    tarefa_id: int,
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    current_student: models.Estudante = Depends(auth.get_current_active_user)
):
    """Permite que o aluno envie arquivos para uma tarefa"""
    print(f"DEBUG: Upload iniciado para tarefa_id={tarefa_id}, estudante_id={current_student.id}")
    
    if not isinstance(current_student, models.Estudante):
        raise HTTPException(status_code=403, detail="Acesso permitido apenas para estudantes.")

    # Validação do tipo de arquivo
    if file.content_type not in ALLOWED_FILE_TYPES:
        raise HTTPException(
            status_code=400,
            detail=f"Tipo de arquivo não permitido. Tipos aceitos: PDF, Word, texto, imagens."
        )

    # Validação do tamanho do arquivo
    file_content = await file.read()
    if len(file_content) > MAX_FILE_SIZE_BYTES:
        raise HTTPException(
            status_code=400,
            detail=f"Arquivo muito grande. Tamanho máximo: {MAX_FILE_SIZE_MB}MB"
        )
    # Não precisa resetar o ponteiro pois já lemos todo o conteúdo

    # Get task with related data using a single query
    stmt = select(models.Tarefa).options(
        selectinload(models.Tarefa.tcc),
        selectinload(models.Tarefa.arquivos)
    ).where(models.Tarefa.id == tarefa_id)
    result = await db.execute(stmt)
    tarefa = result.scalar_one_or_none()
    
    print(f"DEBUG: Tarefa encontrada: {tarefa is not None}")
    if tarefa:
        print(f"DEBUG: Tarefa ID={tarefa.id}, TCC ID={tarefa.tcc_id}, TCC estudante_id={tarefa.tcc.estudante_id}")
    
    if not tarefa:
        print(f"DEBUG: Tarefa {tarefa_id} não encontrada!")
        raise HTTPException(status_code=404, detail="Tarefa não encontrada.")
    if tarefa.tcc.estudante_id != current_student.id:
        print(f"DEBUG: Permissão negada - TCC pertence ao estudante {tarefa.tcc.estudante_id}, mas usuário atual é {current_student.id}")
        raise HTTPException(status_code=403, detail="Você só pode enviar arquivos para suas próprias tarefas.")
        
    # Create upload directory if it doesn't exist
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    
    # Generate unique filename
    unique_id = uuid.uuid4()
    file_extension = Path(file.filename).suffix
    unique_filename = f"{unique_id}{file_extension}"
    file_path = UPLOAD_DIR / unique_filename
    
    try:
        with open(file_path, "wb") as buffer:
            buffer.write(file_content)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Não foi possível salvar o arquivo: {e}")

    # Create arquivo record in database
    arquivo_in = schemas.ArquivoCreate(
        nome_arquivo=file.filename,
        caminho_arquivo=f"uploads/tarefa_files/{unique_filename}"
    )
    
    # Update task status and create arquivo in a single transaction
    tarefa.status = models.StatusTarefa.REVISAR
    novo_arquivo = await crud.create_arquivo(db, arquivo=arquivo_in, tarefa_id=tarefa_id)
    await db.commit()
    
    return novo_arquivo

@router.get("/tarefas/{tarefa_id}/arquivos", response_model=List[schemas.ArquivoPublic])
async def get_task_files(
    tarefa_id: int,
    db: AsyncSession = Depends(get_db),
    current_student: models.Estudante = Depends(auth.get_current_active_user)
):
    """Permite que o aluno visualize os arquivos de uma tarefa"""
    if not isinstance(current_student, models.Estudante):
        raise HTTPException(status_code=403, detail="Acesso permitido apenas para estudantes.")
        
    # Get task with related data using a single query
    stmt = select(models.Tarefa).options(
        selectinload(models.Tarefa.tcc),
        selectinload(models.Tarefa.arquivos)
    ).where(models.Tarefa.id == tarefa_id)
    result = await db.execute(stmt)
    tarefa = result.scalar_one_or_none()
    
    if not tarefa:
        raise HTTPException(status_code=404, detail="Tarefa não encontrada.")
    if tarefa.tcc.estudante_id != current_student.id:
        raise HTTPException(status_code=403, detail="Você só pode visualizar arquivos de suas próprias tarefas.")
    
    return tarefa.arquivos

@router.get("/arquivos/{arquivo_id}/download")
async def download_arquivo(
    arquivo_id: int,
    db: AsyncSession = Depends(get_db),
    current_student: models.Estudante = Depends(auth.get_current_active_user)
):
    """Permite que o aluno baixe arquivos de suas próprias tarefas"""
    if not isinstance(current_student, models.Estudante):
        raise HTTPException(status_code=403, detail="Acesso permitido apenas para estudantes.")
    
    # Get arquivo with related data
    stmt = select(models.Arquivo).options(
        selectinload(models.Arquivo.tarefa).selectinload(models.Tarefa.tcc)
    ).where(models.Arquivo.id == arquivo_id)
    result = await db.execute(stmt)
    arquivo = result.scalar_one_or_none()
    
    if not arquivo:
        raise HTTPException(status_code=404, detail="Arquivo não encontrado.")
    
    if arquivo.tarefa.tcc.estudante_id != current_student.id:
        raise HTTPException(status_code=403, detail="Você não tem permissão para baixar este arquivo.")
    
    # Check if file exists
    file_path = Path(arquivo.caminho_arquivo)
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="Arquivo físico não encontrado.")
    
    return FileResponse(
        path=str(file_path),
        filename=arquivo.nome_arquivo,
        media_type='application/octet-stream'
    )

@router.patch("/tarefas/{tarefa_id}/status", response_model=schemas.TarefaPublic)
async def update_task_status(
    tarefa_id: int,
    status_update: schemas.TarefaUpdate,
    db: AsyncSession = Depends(get_db),
    current_student: models.Estudante = Depends(auth.get_current_active_user)
):
    """Permite que o estudante atualize o status de uma tarefa do seu TCC"""
    if not isinstance(current_student, models.Estudante):
        raise HTTPException(status_code=403, detail="Acesso permitido apenas para estudantes.")

    # Get task with related data using a single query
    stmt = select(models.Tarefa).options(
        selectinload(models.Tarefa.tcc),
        selectinload(models.Tarefa.arquivos)
    ).where(models.Tarefa.id == tarefa_id)
    result = await db.execute(stmt)
    tarefa = result.scalar_one_or_none()
    
    if not tarefa:
        raise HTTPException(status_code=404, detail="Tarefa não encontrada.")
    if tarefa.tcc.estudante_id != current_student.id:
        raise HTTPException(status_code=403, detail="Tarefa não pertence a você.")

    # Update only the status
    tarefa.status = status_update.status
    await db.commit()
    
    # Reload the task with its relationships
    stmt = select(models.Tarefa).options(
        selectinload(models.Tarefa.arquivos)
    ).where(models.Tarefa.id == tarefa_id)
    result = await db.execute(stmt)
    return result.scalar_one()

# Endpoint para aluno enviar convite de orientação para professor
@router.post("/me/convites-orientacao", response_model=ConviteOrientacaoPublic, status_code=201)
async def enviar_convite_orientacao(
    convite: ConviteOrientacaoCreate,
    db: AsyncSession = Depends(get_db),
    current_student: models.Estudante = Depends(auth.get_current_active_user)
):
    """
    Permite que o aluno envie convite de orientação para um professor.
    """
    if not isinstance(current_student, models.Estudante):
        raise HTTPException(status_code=403, detail="Acesso permitido apenas para estudantes.")
    # Impede múltiplos convites pendentes para o mesmo aluno
    convite_pendente = await crud.get_pending_convite_for_estudante(db, current_student.id)
    if convite_pendente:
        raise HTTPException(status_code=409, detail="Você já possui um convite pendente.")
    convite.estudante_id = current_student.id
    novo_convite = await crud.create_convite_orientacao(db, convite, professor_id=convite.professor_id)
    # CORREÇÃO: Busque o convite completo, já com os relacionamentos carregados
    convite_completo = await crud.get_convite_by_id(db, novo_convite.id)
    return convite_completo