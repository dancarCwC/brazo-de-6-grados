% gemelo_base_eje1.m - Gemelo digital de la base contra la telemetria real (sin toolboxes)
% Funciones auxiliares: simular_tf.m e indice_fit.m (misma carpeta).
% Funciona en MATLAB y en GNU Octave. Lee los CSV de ../ensayo/pruebas, simula los modelos
% P1 (1er orden + retardo) y P2 (2do orden) con la entrada medida y calcula el indice FIT.
%   FIT = 100 * (1 - ||y - yhat|| / ||y - mean(y)||)
% Para el modelo en Simulink ejecutar construir_gemelo_simulink.m
clear; clc; parametros_base;
carpeta = fullfile('..', 'ensayo', 'pruebas');
limpias = {'prueba_09_500Hz_L','prueba_10_500Hz_L','prueba_13_500Hz_R','prueba_14_500Hz_R', ...
           'prueba_17_500Hz_L','prueba_18_500Hz_L','prueba_19_500Hz_L','prueba_25_1008Hz_R', ...
           'prueba_27_1225Hz_L','prueba_29_1225Hz_R'};
h = 0.0005;                                   % paso de integracion (s)
FIT = zeros(numel(limpias), 2);
for i = 1:numel(limpias)
  M = dlmread(fullfile(carpeta, [limpias{i} '.csv']), ',', 1, 0);
  t = M(:,1); u = M(:,2); th = M(:,4);
  y1 = simular_tf(P1_num, P1_den, td, t, u, h);
  y2 = simular_tf(P2_num, P2_den, 0,  t, u, h);
  FIT(i,:) = [indice_fit(th, y1) indice_fit(th, y2)];
  if i == 9
    figure; plot(t, th, 'k', 'LineWidth', 2); hold on;
    plot(t, y2, 'Color', [0.96 0.45 0.19]); plot(t, y1, '--', 'Color', [0.15 0.49 0.88]);
    grid on; xlabel('Tiempo (s)'); ylabel('\theta (grados)');
    legend('medido', 'gemelo G2', 'gemelo G1', 'Location', 'northwest');
    title(strrep(limpias{i}, '_', ' '));
  end
end
fprintf('%-22s %8s %8s\n', 'Prueba', 'FIT G1', 'FIT G2');
for i = 1:numel(limpias)
  fprintf('%-22s %7.1f%% %7.1f%%\n', limpias{i}, FIT(i,1), FIT(i,2));
end
fprintf('%-22s %7.1f%% %7.1f%%\n', 'MEDIA', mean(FIT(:,1)), mean(FIT(:,2)));
