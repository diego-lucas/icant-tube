# Extensão iCan'tTube para o Chrome

Adiciona o botão **Enviar para o celular** nas páginas de vídeo do YouTube.
Ao clicar, o servidor do celular baixa o vídeo e ele aparece em
"Ver vídeos em cache" (engrenagem do app) e em "Continuar assistindo".

## Instalar

1. Abra `chrome://extensions` e ligue o **Modo do desenvolvedor**.
2. Clique em **Carregar sem compactação** e escolha esta pasta (`extensao`).
3. (Opcional) Em **Detalhes → Opções da extensão**, troque o endereço do servidor.
   O padrão é `http://100.67.43.118:8090`.

## Menu de contexto

Clique com o botão direito em qualquer link de vídeo do YouTube (ou na página de um vídeo) e escolha **Enviar para o celular**.
Se você já tinha a extensão instalada, clique em recarregar (↻) em `chrome://extensions`.

O PC precisa estar na mesma rede Tailscale do celular.

Esta pasta não é enviada para o celular pelo deploy.
