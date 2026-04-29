export type HandlerNameForm = {
  handler_name: string;
};

export function applyCurrentHandlerName<TForm extends HandlerNameForm>(
  form: TForm,
  handlerName: string,
  readOnly: boolean
): TForm {
  const resolvedHandlerName = handlerName.trim();
  if (readOnly || !resolvedHandlerName || form.handler_name === resolvedHandlerName) {
    return form;
  }
  return { ...form, handler_name: resolvedHandlerName };
}
