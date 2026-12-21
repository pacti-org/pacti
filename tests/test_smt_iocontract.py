import z3
from z3.z3util import get_vars

from pacti.contracts import SmtIoContract
from pacti.iocontract import Var
from pacti.terms.smt.smt import SmtTerm, SmtTermList


def test_contract_rename_variables_updates_interface_and_terms_without_mutation() -> None:
    source = z3.Real("source")
    output = z3.Real("output")
    contract = SmtIoContract.from_z3_terms(
        input_vars=["source"],
        output_vars=["output"],
        assumptions=[source >= 0],
        guarantees=[output == source],
    )

    renamed = contract.rename_variables([("source", "renamed_source"), ("output", "renamed_output")])

    assert renamed.inputvars == [Var("renamed_source")]
    assert renamed.outputvars == [Var("renamed_output")]
    assert Var("renamed_source") in renamed.a.vars + renamed.g.vars
    assert Var("renamed_output") in renamed.g.vars
    assert Var("source") not in renamed.a.vars + renamed.g.vars
    assert Var("output") not in renamed.a.vars + renamed.g.vars
    assert contract.inputvars == [Var("source")]
    assert contract.outputvars == [Var("output")]
    assert Var("source") in contract.a.vars + contract.g.vars
    assert Var("output") in contract.g.vars


def test_to_machine_dict_serializes_contract_fields() -> None:
    input_var = z3.Real("input_var")
    output_var = z3.Real("output_var")
    contract = SmtIoContract.from_z3_terms(
        input_vars=["input_var"],
        output_vars=["output_var"],
        assumptions=[input_var >= 0],
        guarantees=[output_var == input_var],
    )

    assert contract.to_machine_dict() == {
        "input_vars": ["input_var"],
        "output_vars": ["output_var"],
        "assumptions": ["input_var >= 0"],
        "guarantees": ["output_var == input_var"],
    }


def test_boolean_contract_composition() -> None:
    i, o, op = z3.Bools("i o op")
    first = SmtIoContract.from_z3_terms(
        input_vars=["i"],
        output_vars=["o"],
        assumptions=[i == z3.BoolVal(True)],
        guarantees=[o == i],
    )
    second = SmtIoContract.from_z3_terms(
        input_vars=["o"],
        output_vars=["op"],
        assumptions=[o == z3.BoolVal(True)],
        guarantees=[op == o],
    )

    result = first.compose(second)

    assert Var("o") not in result.a.vars + result.g.vars
    assert Var("i") in result.a.vars + result.g.vars
    assert Var("op") in result.g.vars


def test_mixed_boolean_real_contract_composition() -> None:
    enabled = z3.Bool("enabled")
    level = z3.Real("level")
    active = z3.Bool("active")
    first = SmtIoContract.from_z3_terms(
        input_vars=["enabled"],
        output_vars=["level"],
        assumptions=[],
        guarantees=[level == z3.If(enabled, z3.RealVal(1), z3.RealVal(0))],
    )
    second = SmtIoContract.from_z3_terms(
        input_vars=["level"],
        output_vars=["active"],
        assumptions=[level >= 0],
        guarantees=[active == (level > 0)],
    )

    result = first.compose(second)

    result_vars = {
        variable.decl().name(): variable
        for term in result.g.terms
        for variable in get_vars(term.expression)
    }
    expected = SmtTermList([SmtTerm(active == enabled)])
    assert result.g.refines(expected) and expected.refines(result.g)
    assert "level" not in result_vars
    assert result_vars["enabled"].sort() == z3.BoolSort()
    assert result_vars["active"].sort() == z3.BoolSort()


def test_mixed_boolean_real_contract_quotient() -> None:
    enabled = z3.Bool("quotient_enabled")
    level = z3.Real("quotient_level")
    output = z3.Real("quotient_output")
    target = SmtIoContract.from_z3_terms(
        input_vars=["quotient_enabled"],
        output_vars=["quotient_output"],
        assumptions=[],
        guarantees=[output == z3.If(enabled, z3.RealVal(2), z3.RealVal(0))],
    )
    known = SmtIoContract.from_z3_terms(
        input_vars=["quotient_enabled"],
        output_vars=["quotient_level"],
        assumptions=[],
        guarantees=[level == z3.If(enabled, z3.RealVal(1), z3.RealVal(0))],
    )

    residual = target.quotient(known)
    residual_vars = {
        variable.decl().name(): variable
        for term in residual.a.terms + residual.g.terms
        for variable in get_vars(term.expression)
    }

    assert "quotient_enabled" not in residual_vars
    assert residual_vars["quotient_level"].sort() == z3.RealSort()
    assert residual_vars["quotient_output"].sort() == z3.RealSort()
    assert known.compose(residual).refines(target)


def test_term_list_eliminates_mixed_boolean_real_and_integer_variables() -> None:
    flag = z3.Bool("flag")
    temperature = z3.Real("temperature")
    count = z3.Int("count")
    target = SmtTermList([SmtTerm(z3.And(flag, temperature > z3.ToReal(count)))])

    projected, _ = target.elim_vars_by_relaxing(
        SmtTermList(), [Var("flag"), Var("temperature"), Var("count")], simplify=False
    )

    assert len(projected.terms) == 1
    assert z3.is_true(z3.simplify(projected.terms[0].expression))


def test_term_rename_and_behavior_substitution_preserve_sorts() -> None:
    flag = z3.Bool("flag")
    temperature = z3.Real("temperature")
    count = z3.Int("count")
    term = SmtTerm(z3.And(flag, temperature > z3.ToReal(count)))

    renamed = term.rename_variable(Var("flag"), Var("enabled"))

    assert Var("enabled") in renamed.vars
    assert Var("flag") not in renamed.vars
    assert term.contains_behavior({Var("flag"): True, Var("temperature"): 2.5, Var("count"): 2})
    assert not term.contains_behavior(
        {Var("flag"): False, Var("temperature"): 2.5, Var("count"): 2}
    )
