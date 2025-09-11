from pydantic import BaseModel, EmailStr, Field
from typing import Optional, List
from datetime import datetime, date
from app.models import UserRole, StatusEstudante, StatusTCC, StatusTarefa, StatusConvite

# --- Schemas de Autenticação e Token ---
class Token(BaseModel):
    access_token: str
    token_type: str

class TokenData(BaseModel):
    email: Optional[str] = None
    user_type: Optional[str] = None
    role: Optional[UserRole] = None

# --- Schemas Base de Usuário ---
class UserBase(BaseModel):
    email: EmailStr
    nome: str = Field(..., min_length=3, max_length=100)
    telefone: Optional[str] = Field(None, max_length=20)

class UserCreateBase(UserBase):
    password: str = Field(..., min_length=8)

# --- Schemas de Estudante ---

class EstudanteWithTCC(BaseModel):
    id: int
    nome: str
    email: str
    tcc_id: Optional[int] = None

    class Config:
        from_attributes = True

class EstudanteCreate(UserCreateBase):
    matricula: str = Field(..., min_length=5, max_length=20)
    turma: Optional[str] = None
    curso_id: Optional[int] = None

class EstudanteUpdate(BaseModel):
    nome: Optional[str] = None
    email: Optional[EmailStr] = None
    turma: Optional[str] = None
    status: Optional[StatusEstudante] = None
    telefone: Optional[str] = Field(None, max_length=20)

class EstudantePublic(BaseModel):
    id: int
    nome: str
    email: str
    arquivado: bool = False
    tcc_id: Optional[int] = None
    
    class Config:
        from_attributes = True

# --- Schemas de Professor ---
class ProfessorCreate(UserCreateBase):
    siape: str = Field(..., min_length=6, max_length=20)
    departamento: Optional[str] = None
    titulacao: Optional[str] = None
    google_agenda_url: Optional[str] = Field(None, max_length=500)
    role: UserRole = UserRole.PROFESSOR

class ProfessorUpdate(BaseModel):
    nome: Optional[str] = None
    email: Optional[EmailStr] = None
    siape: Optional[str] = None
    departamento: Optional[str] = None
    titulacao: Optional[str] = None
    google_agenda_url: Optional[str] = Field(None, max_length=500)
    role: Optional[UserRole] = None
    telefone: Optional[str] = Field(None, max_length=20)

class ProfessorPublic(UserBase):
    id: int
    siape: str
    departamento: Optional[str] = None
    titulacao: Optional[str] = None
    google_agenda_url: Optional[str] = None
    role: UserRole
    class Config:
        from_attributes = True

# --- Schemas de Curso ---
class CursoBase(BaseModel):
    nome_curso: str = Field(..., min_length=3, max_length=100)

class CursoCreate(CursoBase):
    pass

class CursoUpdate(CursoBase):
    coordenador_id: Optional[int] = None

class CursoPublic(BaseModel):
    id_curso: int
    nome_curso: str
    coordenador: Optional[ProfessorPublic] = None

    class Config:
        from_attributes = True

# --- Schemas de TCC ---
class TCCBase(BaseModel):
    titulo: str
    descricao: Optional[str] = None

class TCCCreate(TCCBase):
    estudante_id: int

class TCCPublic(TCCBase):
    id: int
    status: StatusTCC
    estudante_id: int
    orientador_id: int
    class Config:
        from_attributes = True

class TCCDetailsPublic(TCCPublic):
    estudante: EstudantePublic
    orientador: ProfessorPublic
    class Config:
        from_attributes = True

# --- Schemas de Arquivo de TCC ---
class TCCFileBase(BaseModel):
    tcc_id: int
    filename: str
    filepath: str
    filetype: str

class TCCFileCreate(TCCFileBase):
    pass

class TCCFilePublic(TCCFileBase):
    id: int
    upload_date: datetime
    class Config:
        from_attributes = True

class ArquivoBase(BaseModel):
    nome_arquivo: str
    caminho_arquivo: str

class ArquivoCreate(ArquivoBase):
    pass

class ArquivoPublic(ArquivoBase):
    id: int
    data_upload: datetime
    tarefa_id: int
    class Config:
        from_attributes = True

# --- Schema de Login ---
class LoginRequest(BaseModel):
    email: EmailStr
    password: str

# --- Schemas de Comentário ---
class ComentarioCreate(BaseModel):
    texto: str

class ComentarioUpdate(BaseModel):
    texto: str

class ComentarioPublic(BaseModel):
    id: int
    texto: str
    data_criacao: datetime
    usuario_nome: str
    tarefa_id: int
    class Config:
        from_attributes = True

# --- Schemas de Tarefa ---
class TarefaBase(BaseModel):
    titulo: str = Field(..., min_length=3, max_length=255)
    descricao: Optional[str] = None
    data_entrega: Optional[date] = None

class TarefaCreate(TarefaBase):
    pass

class TarefaUpdate(BaseModel):
    titulo: Optional[str] = Field(None, min_length=3, max_length=255)
    descricao: Optional[str] = None
    data_entrega: Optional[date] = None
    status: Optional[StatusTarefa] = None

class TarefaPublic(BaseModel):
    id: int
    titulo: str
    descricao: str
    status: str  # ou Enum, mas deve aceitar o valor do frontend
    arquivos: List[ArquivoPublic] = []
    comentarios: List[ComentarioPublic] = []
    class Config:
        from_attributes = True

# --- Schemas de Convite de Orientação ---
class ConviteOrientacaoBase(BaseModel):
    titulo_proposto: str = Field(..., min_length=10, max_length=255)
    descricao_proposta: Optional[str] = None

class ConviteOrientacaoCreate(ConviteOrientacaoBase):
    estudante_id: int
    professor_id: int  # <-- Corrigido: campo obrigatório para o backend

class ConviteOrientacaoUpdate(BaseModel):
    status: StatusConvite # O aluno só poderá mudar para ACEITO ou RECUSADO

class ConviteOrientacaoPublic(ConviteOrientacaoBase):
    id: int
    status: StatusConvite
    data_convite: datetime
    data_resposta: Optional[datetime] = None
    professor: ProfessorPublic
    estudante: EstudantePublic

    class Config:
        from_attributes = True

# --- NOVO: Schema de Resposta ao Convite ---
class ConviteRespostaPublic(BaseModel):
    convite: ConviteOrientacaoPublic
    tcc: Optional[TCCPublic] = None

# --- Schemas para Perfil e Senha ---
class ProfileUpdate(BaseModel):
    nome: str = Field(..., min_length=2, max_length=100)
    telefone: Optional[str] = Field(None, max_length=20)

class ChangePassword(BaseModel):
    current_password: str = Field(..., min_length=1)
    new_password: str = Field(..., min_length=6)

# --- Schemas de Comentário ---
class ComentarioCreate(BaseModel):
    texto: str

class ComentarioPublic(BaseModel):
    id: int
    texto: str
    data_criacao: datetime
    usuario_nome: str
    tarefa_id: int
    class Config:
        from_attributes = True