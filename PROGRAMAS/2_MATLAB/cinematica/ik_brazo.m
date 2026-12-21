function [q, ok, todas] = ik_brazo(p, psi, q5, P)
%IK_BRAZO  Cinemática inversa analítica del brazo de 6 GDL (5 ejes + pinza).
%   q = ik_brazo([x y z], psi, q5)
%     p   : posición deseada de la punta de la pinza [x y z] en mm
%     psi : inclinación deseada de la pinza respecto a la horizontal, en grados
%           (-90 = pinza apuntando hacia abajo, 0 = horizontal hacia afuera de la
%           base, 90 = hacia arriba, 180 = horizontal hacia la base).
%           Si se omite o es [], se busca automáticamente una que cumpla los límites.
%     q5  : giro deseado de la pinza (grados), por defecto 0
%   Devuelve q = [q1 q2 q3 q4 q5] en grados, ok = true si respeta los límites,
%   y todas = las 4 soluciones (torre de frente o de espaldas x codo arriba o abajo).
if nargin < 4, P = parametros_brazo(); end
if nargin < 3 || isempty(q5), q5 = 0; end
if nargin < 2 || isempty(psi)
    % búsqueda de una inclinación que dé solución dentro de los límites,
    % empezando por la pinza hacia abajo (posición típica de agarre)
    candidatas = -180:5:175;
    [~, orden] = sort(abs(candidatas + 90));
    for psi_k = candidatas(orden)
        [q, ok, todas] = ik_brazo(p, psi_k, q5, P);
        if ok, return; end
    end
    return
end

x = p(1); y = p(2); z = p(3);
rho = hypot(x, y);
todas = nan(4, 5);
% 1) Base: la torre mira hacia el punto (rp = +rho) o le da la espalda y el brazo
%    se inclina hacia atrás (rp = -rho), como en la postura guardada en SolidWorks.
bases = [atan2d(y, x), atan2d(y, x) - 180];
bases(bases < -180) = bases(bases < -180) + 360;
signos = [1, -1];
fila = 0;
for b = 1:2
    q1 = bases(b);
    % psi se mide en el plano del brazo; si la torre está girada 180°, se refleja
    psi_b = psi; if signos(b) < 0, psi_b = 180 - psi; end
    % 2) Centro de la muñeca: se retrocede dt sobre la dirección de la pinza
    r  = signos(b) * rho - P.dt * cosd(psi_b);
    s  = z - P.d1 - P.dt * sind(psi_b);
    % 3) Codo por la ley de cosenos (dos eslabones a2, a3)
    c3 = (r^2 + s^2 - P.a2^2 - P.a3^2) / (2 * P.a2 * P.a3);
    for k = 1:2
        fila = fila + 1;
        if abs(c3) > 1, continue; end           % fuera del alcance
        q3 = atan2d((3 - 2*k) * sqrt(1 - c3^2), c3);
        q2 = atan2d(s, r) - atan2d(P.a3 * sind(q3), P.a2 + P.a3 * cosd(q3));
        q4 = psi_b - q2 - q3;
        todas(fila, :) = [q1, q2, q3, q4, q5];
    end
end
todas(:, 2:4) = mod(todas(:, 2:4) + 180, 360) - 180;    % ángulos en [-180, 180]
dentro = all(todas >= P.qmin - 1e-6 & todas <= P.qmax + 1e-6, 2) & ~any(isnan(todas), 2);
if any(dentro)
    q = todas(find(dentro, 1), :); ok = true;
else
    q = nan(1, 5); ok = false;   % ninguna solución respeta los límites
end
end
