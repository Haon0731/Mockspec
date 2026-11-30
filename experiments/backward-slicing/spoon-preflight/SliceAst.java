// Research-only expression/statement projection over one admitted compilation unit.
import com.fasterxml.jackson.databind.ObjectMapper;
import java.nio.charset.StandardCharsets;
import java.util.*;
import java.util.stream.Collectors;
import spoon.Launcher;
import spoon.reflect.code.*;
import spoon.reflect.declaration.*;
import spoon.reflect.visitor.filter.TypeFilter;
import spoon.support.compiler.VirtualFile;

public class SliceAst {
    static Map<String,Object> node(CtElement e) {
        Map<String,Object> n = new LinkedHashMap<>();
        String kind = e.getClass().getSimpleName().replaceFirst("^Ct", "").replaceFirst("Impl$", "");
        n.put("kind", kind);
        if (e.getPosition().isValidPosition()) n.put("line", e.getPosition().getLine());
        if (e instanceof CtExpression) n.put("expr", e.toString().replaceAll("\\s+", " "));
        if (e instanceof CtVariableAccess) n.put("name", ((CtVariableAccess<?>) e).getVariable().getSimpleName());
        if (e instanceof CtLocalVariable) n.put("name", ((CtLocalVariable<?>) e).getSimpleName());
        if (e instanceof CtInvocation) {
            CtInvocation<?> call = (CtInvocation<?>) e;
            n.put("name", call.getExecutable().getSimpleName());
            n.put("arity", call.getArguments().size());
            CtExpression<?> receiver = call.getTarget();
            n.put("receiver", receiver == null || receiver.isImplicit() ? "" : receiver.toString());
            if (receiver != null && receiver.getType() != null)
                n.put("owner", receiver.getType().getSimpleName());
        }
        List<Map<String,Object>> children = new ArrayList<>();
        for (CtElement child : e.getDirectChildren()) {
            if (!(child instanceof CtStatement || child instanceof CtExpression || child instanceof CtCatch)) continue;
            if (child.isImplicit() && !(child instanceof CtBlock)) continue;
            Map<String,Object> next = node(child);
            next.put("role", child.getRoleInParent().name());
            children.add(next);
        }
        if (!children.isEmpty()) n.put("children", children);
        return n;
    }

    public static void main(String[] args) throws Exception {
        String source = new String(System.in.readAllBytes(), StandardCharsets.UTF_8);
        Launcher spoon = new Launcher();
        spoon.getEnvironment().setNoClasspath(true);
        spoon.getEnvironment().setCommentEnabled(false);
        spoon.getEnvironment().setComplianceLevel(17);
        spoon.addInputResource(new VirtualFile(source, args[0] + ".java"));
        List<Map<String,Object>> methods = new ArrayList<>();
        for (CtMethod<?> m : spoon.buildModel().getElements(new TypeFilter<>(CtMethod.class))) {
            if (!m.getDeclaringType().getSimpleName().equals(args[0]) || m.getBody() == null) continue;
            methods.add(Map.of("name", m.getSimpleName(), "line", m.getPosition().getLine(),
                "parameters", m.getParameters().stream().map(CtParameter::getSimpleName).collect(Collectors.toList()),
                "body", node(m.getBody())));
        }
        new ObjectMapper().writeValue(System.out, methods);
    }
}
